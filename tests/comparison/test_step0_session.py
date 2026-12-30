"""Step-0 session schema, descriptive binding, and Python/browser strict parity."""
from copy import deepcopy
import csv
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest

from chrome_cdp import ChromeCDP
from test_a3_browser import CHROME
from test_b1_persistence import b1_result
from test_b2_session import chosen, seal
from valpas.comparison import ComparisonValidationError, ReportSettings, Session, Shortlist
from valpas.comparison.browser import build_report_payload, render_report
from valpas.comparison.contracts import BiologicalContext, DecisionNotes, PairDiagnosticPlan, PresentationRoles
from valpas.comparison.session import report_scope, session_content_id


def decision_session(result=None, settings=None, **kwargs):
    return chosen(result, settings).add_decision(
        decision_id='001', decision='investigate', rationale='User interpretation',
        timestamp='2026-11-19T12:00:00Z', **kwargs)


def invalid_notes():
    empty = DecisionNotes().to_dict()
    return [None, [], 'text', {}, dict(empty, extra=None),
            {k: v for k, v in empty.items() if k != 'hypothesis'},
            *[dict(empty, hypothesis=v) for v in ('', False, 1, [], {})]]


def invalid_scopes(scope):
    """Malformed scopes must fail even when identical to the embedded contract."""
    mutations = [
        lambda s: s.pop('presentation'),
        lambda s: s.update(extra=None),
        lambda s: s.update(presentation=None),
        lambda s: s['presentation'].pop('selection_provenance'),
        lambda s: s['presentation'].update(extra=None),
        lambda s: s['presentation'].update(baseline_output_id='unknown'),
        lambda s: s['presentation'].update(exploratory_output_ids=['unknown']),
        lambda s: s['presentation'].update(exploratory_output_ids=[s['output_ids'][0]] * 2),
        lambda s: s['presentation'].update(baseline_output_id=s['output_ids'][0], exploratory_output_ids=[s['output_ids'][0]]),
        lambda s: s['presentation'].update(selection_provenance=''),
        lambda s: s['presentation'].update(selection_provenance=False),
        lambda s: s.update(omit_metadata=True, layer_ids=[], metadata_fields={}, reference_endpoint_ids=[],
                           presentation=dict(s['presentation'], selection_provenance='private')),
        lambda s: s.update(max_depth=True),
        lambda s: s.update(max_depth=9007199254740992),
        lambda s: s.update(query_ids=['']),
        lambda s: s.update(output_ids=[]),
        lambda s: s.update(metadata_fields=[]),
        lambda s: s.update(metadata_fields={'': 'continuous'}),
        lambda s: s.update(metadata_fields={'age': 'unknown'}),
        lambda s: s['candidates'][0].update(extra=None),
        lambda s: s['candidates'][0].update(candidate_ids=['']),
        lambda s: s['candidates'].reverse(),
    ]
    for mutate in mutations:
        value = deepcopy(scope)
        mutate(value)
        yield value


class Step0SessionCase(unittest.TestCase):
    def test_notes_normalization_roundtrip_and_csv(self):
        empty = decision_session()
        self.assertEqual(empty.to_dict()['schema_version'], 2)
        self.assertEqual(empty.to_dict()['decisions'][0]['evidence_notes'], DecisionNotes().to_dict())
        raw = {'hypothesis': '=cmd\n</script> Ω\u2028', 'limiting_evidence': 'Limited observations',
               'alternative_explanation': 'Confounding', 'proposed_follow_up': 'Independent validation'}
        for notes in (raw, DecisionNotes(**raw)):
            with self.subTest(notes=notes):
                session = decision_session(evidence_notes=notes)
                self.assertEqual(Session.from_dict(json.loads(session.to_json())), session)
                self.assertEqual(session.to_dict()['decisions'][0]['evidence_notes'], raw)
                short = session.shortlist()
                self.assertEqual(Shortlist.from_dict(json.loads(short.to_json())), short)
                row = next(csv.DictReader(io.StringIO(short.to_csv())))
                self.assertEqual(json.loads(row['evidence_notes'][1:]), raw)
                self.assertTrue(all(value.startswith("'") for value in row.values()))
        partial = decision_session(evidence_notes={'hypothesis': 'Only a hypothesis'})
        self.assertEqual(partial.to_dict()['decisions'][0]['evidence_notes'],
                         dict(DecisionNotes().to_dict(), hypothesis='Only a hypothesis'))

    def test_strict_serialized_notes_schema_and_scope(self):
        session = decision_session()
        for notes in invalid_notes():
            doc = session.to_dict()
            doc['decisions'][0]['evidence_notes'] = notes
            with self.subTest(notes=notes), self.assertRaises(ComparisonValidationError):
                Session.from_dict(seal(doc))
        doc = session.to_dict()
        del doc['decisions'][0]['evidence_notes']
        with self.assertRaises(ComparisonValidationError):
            Session.from_dict(seal(doc))
        for version in (0, 1, 3, True, '2'):
            with self.subTest(version=version), self.assertRaisesRegex(ComparisonValidationError, 'no migration'):
                Session.from_dict(seal(dict(session.to_dict(), schema_version=version)))
        for scope in invalid_scopes(session.to_dict()['scope']):
            with self.subTest(scope=scope), self.assertRaises(ComparisonValidationError):
                Session.from_dict(seal(dict(session.to_dict(), scope=scope)))
        doc = session.to_dict()
        doc['decisions'][0]['evidence_notes']['hypothesis'] = 'Tampered'
        with self.assertRaisesRegex(ComparisonValidationError, 'checksum'):
            Session.from_dict(doc)

    def test_descriptive_intent_and_context_bind_content_not_science(self):
        result = b1_result()
        session = Session.create(result)
        plan = PairDiagnosticPlan(request_id='plan', query_id='M01', candidate_id='P01',
                                  output_id=result.outputs[0].output_id, layer_id='measured',
                                  selection_scope='inspected')
        context = BiologicalContext(sources=({'source_id': 'local', 'label': 'Local source',
                                               'version': None, 'provenance': 'User declaration'},))
        variants = [replace(result, diagnostic_requests=()),
                    replace(result, diagnostic_requests=(replace(result.diagnostic_requests[0], h=2),)),
                    replace(result, pair_diagnostic_plans=(plan,)),
                    replace(result, biological_context=context)]
        for changed in variants:
            with self.subTest(changed=changed):
                self.assertEqual(changed.comparison_id, result.comparison_id)
                self.assertNotEqual(session_content_id(changed), session_content_id(result))
                with self.assertRaisesRegex(ComparisonValidationError, 'content binding'):
                    session.validate(changed)
        planned = variants[2]
        self.assertNotEqual(session_content_id(planned), session_content_id(replace(
            planned, pair_diagnostic_plans=(replace(plan, selection_provenance='Changed intent'),))))

    def test_presentation_scope_rebind_and_omitted_provenance(self):
        result = b1_result()
        roles = PresentationRoles(baseline_output_id=result.outputs[0].output_id,
                                  exploratory_output_ids=(result.outputs[1].output_id,),
                                  selection_provenance='Private selection rationale')
        settings = ReportSettings(presentation=roles)
        session = decision_session(result)
        with self.assertRaisesRegex(ComparisonValidationError, 'scope changed'):
            session.validate(result, settings)
        rebound = session.rebind_scope(result, settings)
        self.assertEqual(rebound.to_dict()['decisions'], session.to_dict()['decisions'])
        self.assertEqual(rebound.to_dict()['content_id'], session.to_dict()['content_id'])
        self.assertEqual(rebound.to_dict()['scope']['presentation'], roles.to_dict())
        omitted = replace(settings, omit_metadata=True)
        payload = build_report_payload(result, omitted)
        scope = report_scope(payload)
        self.assertEqual(scope['presentation'], dict(roles.to_dict(), selection_provenance=None))
        self.assertNotIn('Private selection rationale', json.dumps(scope))
        Session.create(result, omitted).validate(result, omitted)
        changed = replace(omitted, presentation=replace(roles, selection_provenance='Other private rationale'))
        self.assertEqual(report_scope(build_report_payload(result, changed)), scope)


@unittest.skipUnless(CHROME, 'Existing Chrome required for session JavaScript parity')
class Step0SessionBrowserCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.chrome = ChromeCDP(CHROME, self.root)
        self.addCleanup(self.chrome.close)
        self.result = b1_result()
        path = self.root / 'report.html'
        path.write_text(render_report(self.result)[0])
        self.chrome.open(path)
        payload = build_report_payload(self.result)
        self.chrome.evaluate('window.sessionData=' + json.dumps(payload))

    def test_notes_creation_import_csv_and_strict_python_parity(self):
        session = decision_session(self.result, evidence_notes={'hypothesis': '=cmd\n</script> Ω\u2028'})
        doc = session.to_dict()
        self.chrome.evaluate('window.sessionDoc=' + json.dumps(doc))
        actual = self.chrome.evaluate("""(async()=>{
          const p=valpasSessions(sessionData),d=await p.validate(sessionDoc,'valpas-session');
          return {doc:d,csv:p.csv(d),made:await p.document(d.kind,d.view,d.notes,d.decisions)};
        })()""")
        self.assertEqual(actual['doc'], doc)
        self.assertEqual(actual['made'], doc)
        self.assertEqual(list(csv.reader(io.StringIO(actual['csv']))),
                         list(csv.reader(io.StringIO(session.shortlist().to_csv()))))
        created = self.chrome.evaluate("""(async()=>{
          const p=valpasSessions(sessionData),d=p.clone(sessionDoc);delete d.decisions[0].evidence_notes;
          return p.document(d.kind,d.view,d.notes,d.decisions);
        })()""")
        self.assertEqual(created['decisions'][0]['evidence_notes'], DecisionNotes().to_dict())
        Session.from_dict(created).validate(self.result)
        invalid = []
        for notes in invalid_notes():
            bad = deepcopy(doc)
            bad['decisions'][0]['evidence_notes'] = notes
            invalid.append(seal(bad))
        bad = deepcopy(doc)
        del bad['decisions'][0]['evidence_notes']
        invalid.append(seal(bad))
        invalid.append(seal(dict(doc, schema_version=1)))
        self.chrome.evaluate('window.badDocuments=' + json.dumps(invalid))
        self.assertEqual(self.chrome.evaluate("""(async()=>{
          const p=valpasSessions(sessionData),out=[];
          for(const d of badDocuments){try{await p.validate(d,d.kind);out.push(false);}catch(e){out.push(true);}}
          return out;
        })()"""), [True] * len(invalid))

    def test_scope_validation_parity_including_matching_malformed_contracts(self):
        session = decision_session(self.result)
        scopes = list(invalid_scopes(session.to_dict()['scope']))
        self.chrome.evaluate('window.badScopes=' + json.dumps(scopes))
        self.assertEqual(self.chrome.evaluate("""badScopes.map(scope=>{
          const data=JSON.parse(JSON.stringify(sessionData));data.session_contract.scope=scope;
          try{valpasSessions(data);return false;}catch(e){return true;}
        })"""), [True] * len(scopes))
        roles = PresentationRoles(baseline_output_id=self.result.outputs[0].output_id,
                                  selection_provenance='Private selection rationale')
        for omitted in (False, True):
            settings = ReportSettings(presentation=roles, omit_metadata=omitted)
            payload = build_report_payload(self.result, settings)
            doc = Session.create(self.result, settings).to_dict()
            self.chrome.evaluate('window.roleData=' + json.dumps(payload) + ';window.roleDoc=' + json.dumps(doc))
            self.assertEqual(self.chrome.evaluate("valpasSessions(roleData).validate(roleDoc,'valpas-session')"), doc)
            self.assertTrue(self.chrome.evaluate("""(async()=>{
              try{await valpasSessions(sessionData).validate(roleDoc,'valpas-session');return false;}
              catch(e){return true;}
            })()"""))


if __name__ == '__main__':
    unittest.main()

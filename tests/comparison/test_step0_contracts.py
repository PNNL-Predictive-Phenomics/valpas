"""Step-0 declarations: strict boundaries, exact bindings, no new science."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict, replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_a1_contracts import FIXTURE, descriptor
from test_a3_report import fixture_result, profile_layer
from valpas.comparison import (
    ComparisonInput, ComparisonValidationError, ProfileData, ReportSettings,
    compare_results, load_comparison_input, load_manifest,
)
from valpas.comparison.contracts import (
    BiologicalContext, DecisionNotes, PairDiagnosticPlan, PresentationRoles,
    ProfileProvenance,
)
from valpas.comparison.engine import TABLE_COLUMNS, normalized_descriptor
from valpas.comparison.models import thaw
from valpas.comparison.profiles import observed_mask, pair_profile
from valpas.comparison.session import SESSION_SCHEMA_VERSION, session_content_id
from valpas.comparison.browser import build_report_payload


def plan(result, **changes):
    return PairDiagnosticPlan(**dict(
        request_id='intent-001', query_id='M01', candidate_id='P01',
        output_id=result.outputs[0].output_id, layer_id='measured',
        selection_scope='inspected', **changes))


def context_doc(result):
    return {
        'sources': [{'source_id': 'local', 'label': 'Declared source',
                     'version': None, 'provenance': 'Local evidence only'}],
        'process_memberships': [{
            'source_id': 'local', 'namespace': thaw(result.dataset['candidate_namespace']),
            'candidate_id': 'P01', 'process_id': '001', 'process_label': 'Process',
            'evidence_kind': 'pathway_membership', 'mapping_status': 'direct'}],
        'chemical_identifications': [{
            'record_id': '001', 'source_id': 'local',
            'namespace': thaw(result.dataset['query_namespace']), 'feature_id': 'M01',
            'proposed_ids': ['001', ' 001', 'Ω'], 'mapping_relationship': 'ambiguous',
            'spectral_evidence': None, 'standard_evidence': None,
            'retention_time_evidence': None}],
    }


def reconstructed(result):
    layer = profile_layer(result)
    layer['layer_id'] = 'reconstructed'
    output = result.outputs[0]
    layer['measurement_provenance'] = ProfileProvenance(
        value_kind='reconstructed', output_id=output.output_id,
        configuration_id=output.descriptor['configuration_id'],
        run_id=output.descriptor['run_id'], prediction_context='held_out',
        status_provenance='Explicit saved reconstruction').to_dict()
    return layer


def normalized(output):
    d = normalized_descriptor(output)
    d['data']['inline']['records'] = [
        {'query_id': q, 'candidate_id': c, **asdict(value)}
        for (q, c), value in output.pairs.items()]
    return d


class Step0ContractsCase(unittest.TestCase):
    def setUp(self):
        self.base = fixture_result()

    def test_contract_unknown_keys_and_malformed_objects(self):
        contracts = [PresentationRoles(), ProfileProvenance(), DecisionNotes(),
                     plan(self.base), BiologicalContext.from_dict(context_doc(self.base))]
        for value in contracts:
            cls = type(value)
            self.assertEqual(cls.from_dict(value.to_dict()), value)
            for invalid in (None, [], False, 'text', 1):
                with self.subTest(cls=cls, invalid=invalid), self.assertRaises(ComparisonValidationError):
                    cls.from_dict(invalid)
            for key in ('unknown', 1, None):
                doc = value.to_dict()
                doc[key] = None
                with self.subTest(cls=cls, key=key), self.assertRaises(ComparisonValidationError):
                    cls.from_dict(doc)
        with self.assertRaises(ComparisonValidationError):
            PairDiagnosticPlan.from_dict({})

    def test_roles_notes_and_provenance_strict_types(self):
        for bad in ('', 1, False, [], {}):
            for cls, field in ((PresentationRoles, 'baseline_output_id'),
                               (PresentationRoles, 'selection_provenance'),
                               (DecisionNotes, 'hypothesis'),
                               (DecisionNotes, 'limiting_evidence'),
                               (DecisionNotes, 'alternative_explanation'),
                               (DecisionNotes, 'proposed_follow_up'),
                               (ProfileProvenance, 'status_provenance')):
                with self.subTest(cls=cls, field=field, bad=bad), self.assertRaises(ComparisonValidationError):
                    cls.from_dict({field: bad})
        for bad in ('one', None, {}, ['one', 'one'], [1], [False]):
            with self.subTest(bad=bad), self.assertRaises(ComparisonValidationError):
                PresentationRoles(exploratory_output_ids=bad)
        with self.assertRaisesRegex(ComparisonValidationError, 'disjoint'):
            PresentationRoles('one', ['one'])
        for doc in ({'value_kind': 'guess'}, {'value_kind': []},
                    {'prediction_context': []}, {'prediction_context': 'held_out'},
                    {'value_kind': 'reconstructed'}, {'output_id': 'one'},
                    {'output_id': 'one', 'configuration_id': 'cfg'},
                    {'run_id': False}):
            with self.subTest(doc=doc), self.assertRaises(ComparisonValidationError):
                ProfileProvenance.from_dict(doc)

    def test_plan_strict_types_and_coupled_declarations(self):
        valid = plan(self.base).to_dict()
        invalid = {
            'request_id': [None, False, '', []], 'query_id': [1, []],
            'candidate_id': [False, {}], 'output_id': [None], 'layer_id': [''],
            'selection_scope': ['all_pairs', [], None], 'selection_provenance': [False, ''],
            'computation_policy': ['infer', []], 'omission_mode': ['all', {}],
            'within_group': [1, None, 'false'], 'group_field': ['condition', False],
            'group_role': ['batch'], 'fidelity_metrics': ['rmse', ['unknown'], ['rmse', 'rmse']],
            'reconstruction_layer_id': ['', False, 'reconstructed'],
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ComparisonValidationError):
                    PairDiagnosticPlan.from_dict(dict(valid, **{field: value}))
        for changes in ({'within_group': True}, {'omission_mode': 'whole_group'},
                        {'fidelity_metrics': ['rmse']}):
            with self.subTest(changes=changes), self.assertRaises(ComparisonValidationError):
                PairDiagnosticPlan.from_dict(dict(valid, **changes))

    def test_context_nested_unknown_types_and_source_binding(self):
        valid = context_doc(self.base)
        for collection in valid:
            for bad in (None, {}, 'rows', [None], [dict(valid[collection][0], extra=True)]):
                with self.subTest(collection=collection, bad=bad), self.assertRaises(ComparisonValidationError):
                    BiologicalContext.from_dict(dict(valid, **{collection: bad}))
        mutations = [
            lambda d: d['sources'].append(deepcopy(d['sources'][0])),
            lambda d: d['chemical_identifications'].append(deepcopy(d['chemical_identifications'][0])),
            lambda d: d['sources'][0].update(source_id=False),
            lambda d: d['sources'][0].update(version=[]),
            lambda d: d['process_memberships'][0].update(source_id='missing'),
            lambda d: d['process_memberships'][0].update(evidence_kind=[]),
            lambda d: d['process_memberships'][0].update(mapping_status='certain'),
            lambda d: d['process_memberships'][0]['namespace'].update(extra=True),
            lambda d: d['chemical_identifications'][0].update(proposed_ids=['001', '001']),
            lambda d: d['chemical_identifications'][0].update(proposed_ids=[1]),
            lambda d: d['chemical_identifications'][0].update(spectral_evidence=False),
        ]
        for mutate in mutations:
            doc = deepcopy(valid)
            mutate(doc)
            with self.subTest(doc=doc), self.assertRaises(ComparisonValidationError):
                BiologicalContext.from_dict(doc)
        for collection, field in (('process_memberships', 'candidate_id'),
                                  ('chemical_identifications', 'feature_id')):
            for mismatch in ('axis', 'namespace'):
                doc = deepcopy(valid)
                if mismatch == 'axis':
                    doc[collection][0][field] = 'not-declared'
                else:
                    doc[collection][0]['namespace']['modality'] = 'wrong'
                with self.subTest(collection=collection, mismatch=mismatch), self.assertRaises(ComparisonValidationError):
                    replace(self.base, biological_context=BiologicalContext.from_dict(doc))

    def test_direct_manifest_and_result_validate_roles_profiles_and_types(self):
        manifest = load_manifest(FIXTURE / 'manifest.json')
        for target in (manifest, self.base):
            for roles in (PresentationRoles(baseline_output_id='unknown'),
                          PresentationRoles(exploratory_output_ids=['unknown'])):
                with self.subTest(target=type(target), roles=roles), self.assertRaises(ComparisonValidationError):
                    replace(target, report_settings=ReportSettings(presentation=roles))
            for changes in ({'report_settings': {}}, {'profiles': {}}, {'sample_metadata': {}},
                            {'pair_diagnostic_plans': {}}, {'pair_diagnostic_plans': [plan(self.base).to_dict()]},
                            {'biological_context': {}}, {'outputs': [None]}):
                with self.subTest(changes=changes), self.assertRaises(ComparisonValidationError):
                    replace(target, **changes)
            layer = profile_layer(self.base)
            layer['dataset']['query_namespace']['id'] = 'wrong'
            with self.assertRaises(ComparisonValidationError):
                replace(target, profiles=ProfileData([layer]))
        roles = PresentationRoles(self.base.outputs[0].output_id, [self.base.outputs[1].output_id])
        self.assertEqual(replace(manifest, report_settings=ReportSettings(presentation=roles)).report_settings.presentation, roles)

    def test_exact_reconstruction_binding_and_namespace(self):
        intent = replace(plan(self.base), reconstruction_layer_id='reconstructed', fidelity_metrics=['rmse'])
        measured = profile_layer(self.base)
        good = reconstructed(self.base)
        profiles = ProfileData([measured, good])
        intent.validate_binding(self.base.outputs, profiles, None)
        replace(self.base, profiles=profiles, pair_diagnostic_plans=[intent])
        for field in ('output_id', 'configuration_id', 'run_id'):
            bad = deepcopy(good)
            bad['measurement_provenance'][field] = 'unknown'
            with self.subTest(field=field), self.assertRaises(ComparisonValidationError):
                replace(self.base, profiles=ProfileData([measured, bad]), pair_diagnostic_plans=[intent])
            with self.subTest(direct=field), self.assertRaises(ComparisonValidationError):
                intent.validate_binding(self.base.outputs, ProfileData([measured, bad]), None)
        for role in ('query', 'candidate'):
            bad = deepcopy(good)
            bad['dataset'][role + '_namespace']['id'] = 'other'
            with self.subTest(role=role), self.assertRaisesRegex(ComparisonValidationError, 'namespace'):
                intent.validate_binding(self.base.outputs, ProfileData([measured, bad]), None)
        other = self.base.outputs[1]
        bad = deepcopy(good)
        bad['measurement_provenance'].update(output_id=other.output_id,
            configuration_id=other.descriptor['configuration_id'], run_id=other.descriptor['run_id'])
        with self.assertRaises(ComparisonValidationError):
            intent.validate_binding(self.base.outputs, ProfileData([measured, bad]), None)
        for kind, raw in (('raw', False), ('imputed', True), ('zero_replaced', True), ('reconstructed', True)):
            bad = deepcopy(good)
            bad['raw_unimputed'] = raw
            bad['measurement_provenance']['value_kind'] = kind
            bad['measurement_provenance']['prediction_context'] = 'unknown'
            with self.subTest(kind=kind), self.assertRaises(ComparisonValidationError):
                ProfileData([bad])

    def test_missing_features_masks_and_observations_remain_availability(self):
        for missing in ('features', 'masks', 'observations'):
            layer = profile_layer(self.base)
            if missing == 'features':
                layer['features'] = []
            elif missing == 'masks':
                layer['mask_source'] = 'unavailable'
                for feature in layer['features']:
                    feature['observed'] = None
            else:
                layer['observation_ids'].pop()
                for feature in layer['features']:
                    feature['values'].pop()
                    feature['observed'].pop()
            profiles = ProfileData([layer])
            result = replace(self.base, profiles=profiles, pair_diagnostic_plans=[plan(self.base)])
            evidence = pair_profile(profiles.layers[0], result.dataset, 'M01', 'P01')
            self.assertEqual(evidence['status'], 'unavailable')
            self.assertEqual(evidence['reason'], {'features': 'missing_feature', 'masks': 'original_mask_unavailable',
                                                'observations': 'missing_required_observations'}[missing])
        profiles = ProfileData([profile_layer(self.base)])
        for changes in ({'query_id': 'missing'}, {'candidate_id': 'missing'},
                        {'output_id': 'missing'}, {'layer_id': 'missing'}):
            with self.subTest(changes=changes), self.assertRaises(ComparisonValidationError):
                replace(self.base, profiles=profiles, pair_diagnostic_plans=[replace(plan(self.base), **changes)])
        with self.assertRaisesRegex(ComparisonValidationError, 'duplicate'):
            replace(self.base, profiles=profiles, pair_diagnostic_plans=[plan(self.base)] * 2)

    def test_zero_is_not_a_mask_and_unknown_is_not_observed(self):
        for mode in ('explicit_original', 'raw_finite', 'unavailable'):
            layer = profile_layer(self.base)
            layer['mask_source'] = mode
            layer['raw_unimputed'] = mode == 'raw_finite'
            for feature in layer['features']:
                feature['values'] = [0, 0, 1, None, 0, 5]
                feature['observed'] = [True, False, True, False, True, True] if mode == 'explicit_original' else None
            profile = ProfileData([layer]).layers[0]
            expected = {'explicit_original': (True, False, True, False, True, True),
                        'raw_finite': (True, True, True, False, True, True), 'unavailable': None}[mode]
            self.assertEqual(observed_mask(profile, profile['features'][0]), expected)

    def test_profile_nested_unknown_keys_and_strict_types(self):
        mutations = [
            lambda d: d.update(extra=True),
            lambda d: d.update(raw_unimputed=1),
            lambda d: d.update(subset_extra_observations=0),
            lambda d: d.update(mask_source=[]),
            lambda d: d.update(algorithm_layers=[]),
            lambda d: d.update(measurement_provenance=None),
            lambda d: d.update(measurement_provenance={'extra': True}),
            lambda d: d['features'][0].update(extra=True),
            lambda d: d['features'][0]['namespace'].update(extra=True),
            lambda d: d['features'][0]['values'].__setitem__(0, False),
            lambda d: d['features'][0]['values'].__setitem__(0, '0'),
            lambda d: d['features'][0]['observed'].__setitem__(0, 1),
        ]
        for mutate in mutations:
            layer = profile_layer(self.base)
            mutate(layer)
            with self.subTest(layer=layer), self.assertRaises(ComparisonValidationError):
                ProfileData([layer])
        for field, value in (('algorithm_layers', {}), ('algorithm_layers', {'unknown': 'same'})):
            layer = profile_layer(self.base)
            layer[field] = value
            with self.assertRaises(ComparisonValidationError):
                replace(self.base, profiles=ProfileData([layer]))

    def test_grouped_plan_requires_supplied_categorical_metadata(self):
        from valpas.comparison import SampleMetadata
        metadata = SampleMetadata.from_dict({
            'schema_version': 1, 'dataset': thaw(self.base.dataset),
            'fields': {'condition': 'categorical', 'age': 'continuous'}, 'records': []})
        profiles = ProfileData([profile_layer(self.base)])
        grouped = replace(plan(self.base), omission_mode='whole_group',
                          group_field='condition', group_role='experimental condition', within_group=True)
        replace(self.base, profiles=profiles, sample_metadata=metadata, pair_diagnostic_plans=[grouped])
        for field in ('age', 'unknown'):
            with self.subTest(field=field), self.assertRaises(ComparisonValidationError):
                replace(self.base, profiles=profiles, sample_metadata=metadata,
                        pair_diagnostic_plans=[replace(grouped, group_field=field)])
        with self.assertRaises(ComparisonValidationError):
            replace(self.base, profiles=profiles, pair_diagnostic_plans=[grouped])
        for value in (None, False, 1, [], ''):
            with self.subTest(value=value), self.assertRaises(ComparisonValidationError):
                replace(grouped, group_role=value)

    def test_normalized_records_reject_coercion_and_malformed_keys(self):
        d = normalized(load_comparison_input(descriptor()))
        for field, values in {'score': ['0.1', '', False, float('nan')],
                              'rank': ['1', '', False], 'count': ['2', False],
                              'reason': ['', False, [], {}], 'status': [False, [], {}]}.items():
            for value in values:
                bad = deepcopy(d)
                bad['data']['inline']['records'][0][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ComparisonValidationError):
                    load_comparison_input(bad)
        for key in ('unknown', 1):
            bad = deepcopy(d)
            bad['data']['inline']['records'][0][key] = None
            with self.assertRaises(ComparisonValidationError):
                load_comparison_input(bad)
        for pairs in (None, [], 'pairs'):
            with self.assertRaises(ComparisonValidationError):
                ComparisonInput(d, pairs)
        bad = descriptor()
        bad['configuration']['training_features'] = {1: 'malformed'}
        with self.assertRaises(ComparisonValidationError):
            load_comparison_input(bad)

    def test_detachment_of_contracts_profiles_normalized_inputs_and_results(self):
        raw_context = context_doc(self.base)
        context = BiologicalContext.from_dict(raw_context)
        raw_context['chemical_identifications'][0]['proposed_ids'].clear()
        detached = context.to_dict()
        detached['sources'][0]['label'] = 'mutated'
        self.assertEqual(context.chemical_identifications[0]['proposed_ids'], ('001', ' 001', 'Ω'))
        self.assertEqual(context.sources[0]['label'], 'Declared source')
        with self.assertRaises(TypeError):
            context.sources[0]['label'] = 'mutated'
        with self.assertRaises(FrozenInstanceError):
            context.sources = ()
        exploratory = [self.base.outputs[1].output_id]
        roles = PresentationRoles(exploratory_output_ids=exploratory)
        exploratory.clear()
        self.assertEqual(len(roles.exploratory_output_ids), 1)
        layer = profile_layer(self.base)
        profiles = ProfileData([layer])
        layer['features'][0]['values'][0] = 999
        profiles.to_dict()['layers'][0]['features'].clear()
        self.assertEqual(profiles.layers[0]['features'][0]['values'][0], 1)
        d = normalized(load_comparison_input(descriptor()))
        output = load_comparison_input(d)
        saved = output.pair('q', 'a')
        d['data']['inline']['records'][0]['score'] = 999
        self.assertEqual(output.pair('q', 'a'), saved)
        self.assertEqual(output.descriptor['data']['inline']['records'][0]['score'], saved.score)
        dataset, outputs = thaw(self.base.dataset), list(self.base.outputs)
        summaries, fingerprints = thaw(self.base.summaries), thaw(self.base.input_fingerprints)
        changed = replace(self.base, dataset=dataset, outputs=outputs, summaries=summaries,
                          input_fingerprints=fingerprints)
        dataset['observation_ids'].clear()
        outputs.clear()
        summaries.clear()
        fingerprints.clear()
        self.assertEqual(changed.dataset, self.base.dataset)
        self.assertEqual(changed.outputs, self.base.outputs)
        self.assertEqual(changed.summaries, self.base.summaries)
        self.assertEqual(changed.input_fingerprints, self.base.input_fingerprints)
        manifest = load_manifest(FIXTURE / 'manifest.json')
        dataset, outputs = thaw(manifest.dataset), list(manifest.outputs)
        detached_manifest = replace(manifest, dataset=dataset, outputs=outputs)
        dataset['observation_ids'].clear()
        outputs.clear()
        self.assertEqual(detached_manifest.dataset, manifest.dataset)
        self.assertEqual(detached_manifest.outputs, manifest.outputs)

    def test_manifest_integration_science_unchanged_and_descriptive_identity_separate(self):
        doc = {'schema_version': 1, 'dataset': thaw(self.base.dataset),
               'settings': self.base.settings.to_dict(),
               'outputs': [normalized(o) for o in self.base.outputs],
               'profiles': ProfileData([profile_layer(self.base), reconstructed(self.base)]).to_dict(),
               'report': {'presentation': PresentationRoles(self.base.outputs[0].output_id,
                   [self.base.outputs[1].output_id], 'User-selected baseline').to_dict()},
               'pair_diagnostic_plans': [plan(self.base).to_dict()],
               'biological_context': context_doc(self.base)}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'manifest.json'
            path.write_text(json.dumps(doc), encoding='utf-8')
            manifest = load_manifest(path)
            with patch('valpas.comparison.diagnostics.covariance_diagnostic', side_effect=AssertionError('computed')):
                result = compare_results(manifest)
            self.assertEqual(result.comparison_id, self.base.comparison_id)
            self.assertEqual(result.input_fingerprints, self.base.input_fingerprints)
            for name in TABLE_COLUMNS:
                self.assertEqual(list(result.iter_table(name)), list(self.base.iter_table(name)), name)
            for old, new in zip(self.base.outputs, result.outputs):
                self.assertEqual(old.query_ids, new.query_ids)
                self.assertEqual(old.candidate_ids, new.candidate_ids)
                self.assertEqual(old.pairs, new.pairs)
            self.assertNotEqual(session_content_id(result), session_content_id(self.base))
            changed = replace(result, pair_diagnostic_plans=[replace(plan(self.base), selection_provenance='New intent')])
            self.assertEqual(changed.comparison_id, result.comparison_id)
            self.assertNotEqual(session_content_id(changed), session_content_id(result))
            payload = build_report_payload(result)
            self.assertEqual(payload['session_contract']['schema_version'], SESSION_SCHEMA_VERSION)
            self.assertEqual(SESSION_SCHEMA_VERSION, 2)
            self.assertEqual(payload['report_settings']['presentation'], doc['report']['presentation'])
            self.assertEqual(payload['pair_diagnostics_status'], 'not_computed')
            self.assertEqual(payload['pair_diagnostic_plans'], doc['pair_diagnostic_plans'])
            self.assertEqual(payload['biological_context']['sources'], doc['biological_context']['sources'])
            # HTML metadata omission drops descriptive declarations, never science.
            private = replace(ReportSettings.from_dict(doc['report']), omit_metadata=True)
            omitted = build_report_payload(result, private)
            self.assertEqual(omitted['comparison_id'], payload['comparison_id'])
            self.assertEqual(omitted['pair_diagnostics_status'], 'not_computed')
            self.assertEqual(omitted['pair_diagnostic_plans'], [])
            self.assertIsNone(omitted['biological_context'])
            self.assertIsNone(omitted['report_settings']['presentation']['selection_provenance'])
            self.assertEqual(omitted['report_settings']['presentation']['baseline_output_id'],
                             doc['report']['presentation']['baseline_output_id'])
            text = json.dumps(omitted)
            for secret in ('User-selected baseline', 'Local evidence only', 'intent-001'):
                self.assertNotIn(secret, text)
            self.assertEqual(result.comparison_id, self.base.comparison_id)
            self.assertEqual(len(result.pair_diagnostic_plans), 1)
            self.assertIsNotNone(result.biological_context)
            for mutate in (
                lambda d: d.update(unknown=True),
                lambda d: d['report']['presentation'].update(baseline_output_id='missing'),
                lambda d: d.update(pair_diagnostic_plans={}),
                lambda d: d['pair_diagnostic_plans'][0].update(extra=True),
                lambda d: d['profiles']['layers'][1]['measurement_provenance'].update(run_id='other'),
                lambda d: d['biological_context']['sources'][0].update(extra=True),
            ):
                bad = deepcopy(doc)
                mutate(bad)
                path.write_text(json.dumps(bad), encoding='utf-8')
                with self.subTest(bad=bad), self.assertRaises(ComparisonValidationError):
                    load_manifest(path)


if __name__ == '__main__':
    unittest.main()

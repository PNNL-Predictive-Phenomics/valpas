"""Unified evidence-workspace contracts; validation only, no computations or I/O."""
from dataclasses import MISSING, dataclass, fields
from .models import (ComparisonInput, fail, freeze, thaw, keys, text, ids,
                     namespace, validate_identity)


def optional_text(value, field):
    if value is not None:
        text(value, field)


def choice(value, allowed, field):
    if not isinstance(value, str) or value not in allowed:
        fail(field, 'unsupported value')


class Contract:
    def to_dict(self):
        return {f.name: thaw(getattr(self, f.name)) for f in fields(self)}

    @classmethod
    def from_dict(cls, value):
        required = tuple(f.name for f in fields(cls)
                         if f.default is MISSING and f.default_factory is MISSING)
        optional = tuple(f.name for f in fields(cls) if f.name not in required)
        keys(value, required, optional, cls.__name__)
        return cls(**value)


@dataclass(frozen=True)
class PresentationRoles(Contract):
    baseline_output_id: str | None = None
    exploratory_output_ids: tuple = ()
    selection_provenance: str | None = None

    def __post_init__(self):
        optional_text(self.baseline_output_id, 'presentation.baseline_output_id')
        optional_text(self.selection_provenance, 'presentation.selection_provenance')
        object.__setattr__(self, 'exploratory_output_ids', ids(self.exploratory_output_ids,
                           'presentation.exploratory_output_ids', allow_empty=True))
        if self.baseline_output_id in self.exploratory_output_ids:
            fail('presentation', 'baseline and exploratory roles must be disjoint')

    def validate_binding(self, outputs):
        selected = set(self.exploratory_output_ids)
        if self.baseline_output_id is not None:
            selected.add(self.baseline_output_id)
        if selected - {o.output_id for o in outputs}:
            fail('presentation', 'unknown output ID')


@dataclass(frozen=True)
class ProfileProvenance(Contract):
    value_kind: str = 'unknown'
    output_id: str | None = None
    configuration_id: str | None = None
    run_id: str | None = None
    prediction_context: str = 'unknown'
    status_provenance: str | None = None

    def __post_init__(self):
        choice(self.value_kind, ('unknown', 'raw', 'transformed', 'imputed', 'zero_replaced', 'reconstructed'), 'profile.value_kind')
        choice(self.prediction_context, ('unknown', 'fitted_condition', 'masked_cell', 'held_out'), 'profile.prediction_context')
        for name in ('output_id', 'configuration_id', 'run_id', 'status_provenance'):
            optional_text(getattr(self, name), 'profile.' + name)
        bound = [getattr(self, k) is not None for k in ('output_id', 'configuration_id', 'run_id')]
        if any(bound) != all(bound) or (self.value_kind == 'reconstructed' and not all(bound)):
            fail('profile.binding', 'complete output/configuration/run binding required for reconstruction')
        if self.value_kind != 'reconstructed' and self.prediction_context != 'unknown':
            fail('profile.prediction_context', 'requires reconstructed values')

    def validate_layer(self, layer):
        if self.value_kind in ('imputed', 'zero_replaced', 'reconstructed') and layer['raw_unimputed']:
            fail('profile.value_kind', 'contradicts raw/unimputed declaration')
        if self.value_kind == 'raw' and not layer['raw_unimputed']:
            fail('profile.value_kind', 'raw values require raw/unimputed declaration')

    def validate_binding(self, layer, outputs):
        self.validate_layer(layer)
        if self.output_id is not None:
            output = next((o for o in outputs if o.output_id == self.output_id), None)
            if output is None or any(getattr(self, k) != output.descriptor[k] for k in ('configuration_id', 'run_id')):
                fail('profile.binding', 'output/configuration/run mismatch')
            for role in ('query', 'candidate'):
                name = role + '_namespace'
                if layer['dataset'][name] != output.descriptor['identity'][name]:
                    fail('profile.binding', 'output namespace mismatch')


@dataclass(frozen=True)
class PairDiagnosticPlan(Contract):
    """Explicit pair-local intent. S2 execution is not implemented by this type."""
    request_id: str
    query_id: str
    candidate_id: str
    output_id: str
    layer_id: str
    selection_scope: str
    selection_provenance: str | None = None
    computation_policy: str = 'pair_observed_v1'
    omission_mode: str = 'none'
    group_field: str | None = None
    group_role: str | None = None
    within_group: bool = False
    reconstruction_layer_id: str | None = None
    fidelity_metrics: tuple = ()

    def __post_init__(self):
        for name in ('request_id', 'query_id', 'candidate_id', 'output_id', 'layer_id'):
            text(getattr(self, name), 'pair_diagnostic_plans.' + name)
        choice(self.selection_scope, ('inspected', 'pinned', 'explicit_export'), 'pair_diagnostic_plans.selection_scope')
        optional_text(self.selection_provenance, 'pair_diagnostic_plans.selection_provenance')
        choice(self.computation_policy, ('pair_observed_v1',), 'pair_diagnostic_plans.computation_policy')
        choice(self.omission_mode, ('none', 'single_observation', 'whole_group'), 'pair_diagnostic_plans.omission_mode')
        if type(self.within_group) is not bool:
            fail('pair_diagnostic_plans.within_group', 'expected boolean')
        for name in ('group_field', 'group_role'):
            if self.omission_mode == 'whole_group' or self.within_group:
                text(getattr(self, name), 'pair_diagnostic_plans.' + name)
            elif getattr(self, name) is not None:
                fail('pair_diagnostic_plans.' + name, 'must be null without grouping')
        metrics = ids(self.fidelity_metrics, 'pair_diagnostic_plans.fidelity_metrics', allow_empty=True)
        if set(metrics) - {'signed_cosine', 'centered_correlation', 'rmse'}:
            fail('pair_diagnostic_plans.fidelity_metrics', 'unsupported metric')
        object.__setattr__(self, 'fidelity_metrics', metrics)
        optional_text(self.reconstruction_layer_id, 'pair_diagnostic_plans.reconstruction_layer_id')
        if bool(metrics) != (self.reconstruction_layer_id is not None):
            fail('pair_diagnostic_plans', 'fidelity metrics and reconstruction layer required together')

    def validate_binding(self, outputs, profiles, metadata):
        output = next((o for o in outputs if o.output_id == self.output_id), None)
        if output is None or self.query_id not in output.query_ids or self.candidate_id not in output.candidate_ids:
            fail('pair_diagnostic_plans', 'pair outside declared output axes')
        from .profiles import ProfileData
        from .diagnostics import SampleMetadata
        if profiles is not None and not isinstance(profiles, ProfileData):
            fail('profiles', 'expected validated ProfileData')
        if metadata is not None and not isinstance(metadata, SampleMetadata):
            fail('sample_metadata', 'expected validated SampleMetadata')
        layers = {l['layer_id']: l for l in profiles.layers} if profiles else {}
        if self.layer_id not in layers:
            fail('pair_diagnostic_plans.layer_id', 'unknown saved layer')
        # Bind declarations, not feature availability: absent rows/masks are honest
        # unavailable evidence, never a reason to invent values or reject intent.
        for role in ('query', 'candidate'):
            name = role + '_namespace'
            if layers[self.layer_id]['dataset'][name] != output.descriptor['identity'][name]:
                fail('pair_diagnostic_plans.layer_id', 'output namespace mismatch')
        ProfileProvenance.from_dict(layers[self.layer_id]['measurement_provenance']).validate_binding(
            layers[self.layer_id], outputs)
        if self.group_field is not None and (metadata is None or metadata.fields.get(self.group_field) != 'categorical'):
            fail('pair_diagnostic_plans.group_field', 'requires supplied categorical metadata')
        if self.reconstruction_layer_id is not None:
            layer = layers.get(self.reconstruction_layer_id)
            p = layer['measurement_provenance'] if layer else {}
            if p.get('value_kind') != 'reconstructed' or p.get('output_id') != self.output_id:
                fail('pair_diagnostic_plans.reconstruction_layer_id', 'requires reconstructed layer bound to this output')


            ProfileProvenance.from_dict(p).validate_binding(layer, outputs)


@dataclass(frozen=True)
class DecisionNotes(Contract):
    hypothesis: str | None = None
    limiting_evidence: str | None = None
    alternative_explanation: str | None = None
    proposed_follow_up: str | None = None

    def __post_init__(self):
        for f in fields(self):
            optional_text(getattr(self, f.name), 'decision.evidence_notes.' + f.name)


@dataclass(frozen=True)
class BiologicalContext(Contract):
    """Local source-specific declarations; no recovery, counting or enrichment."""
    sources: tuple = ()
    process_memberships: tuple = ()
    chemical_identifications: tuple = ()

    def __post_init__(self):
        for name in ('sources', 'process_memberships', 'chemical_identifications'):
            if not isinstance(getattr(self, name), (list, tuple)):
                fail('biological_context.' + name, 'expected a list')
        source_ids = set()
        for row in self.sources:
            keys(row, ('source_id', 'label', 'version', 'provenance'), field='biological_context.sources')
            sid = text(row['source_id'], 'biological_context.source_id')
            if sid in source_ids:
                fail('biological_context.source_id', 'duplicate ID')
            source_ids.add(sid)
            text(row['label'], 'biological_context.label')
            for name in ('version', 'provenance'):
                optional_text(row[name], 'biological_context.' + name)
        for row in self.process_memberships:
            keys(row, ('source_id', 'namespace', 'candidate_id', 'process_id', 'process_label',
                       'evidence_kind', 'mapping_status'), field='biological_context.process_memberships')
            for name in ('candidate_id', 'process_id', 'process_label'):
                text(row[name], 'biological_context.' + name)
            choice(row['evidence_kind'], ('pathway_membership', 'curated_reaction', 'inferred_reaction'), 'biological_context.evidence_kind')
            choice(row['mapping_status'], ('direct', 'inferred', 'ambiguous', 'unknown'), 'biological_context.mapping_status')
        seen = set()
        for row in self.chemical_identifications:
            keys(row, ('record_id', 'source_id', 'namespace', 'feature_id', 'proposed_ids', 'mapping_relationship',
                       'spectral_evidence', 'standard_evidence', 'retention_time_evidence'), field='biological_context.chemical_identifications')
            rid = text(row['record_id'], 'biological_context.record_id')
            if rid in seen:
                fail('biological_context.record_id', 'duplicate ID')
            seen.add(rid)
            text(row['feature_id'], 'biological_context.feature_id')
            ids(row['proposed_ids'], 'biological_context.proposed_ids', allow_empty=True)
            for name in ('mapping_relationship', 'spectral_evidence', 'standard_evidence', 'retention_time_evidence'):
                optional_text(row[name], 'biological_context.' + name)
        for row in (*self.process_memberships, *self.chemical_identifications):
            namespace(row['namespace'], 'biological_context.namespace')
            text(row['source_id'], 'biological_context.source_id')
            if row['source_id'] not in source_ids:
                fail('biological_context.source_id', 'unknown local source')
        for name in ('sources', 'process_memberships', 'chemical_identifications'):
            object.__setattr__(self, name, freeze(getattr(self, name)))

    def validate_binding(self, dataset, outputs):
        candidates = {c for o in outputs for c in o.candidate_ids}
        queries = {q for o in outputs for q in o.query_ids}
        for row in self.process_memberships:
            if row['namespace'] != dataset['candidate_namespace'] or row['candidate_id'] not in candidates:
                fail('biological_context.process_memberships', 'candidate outside comparison namespace/axes')
        for row in self.chemical_identifications:
            if row['namespace'] != dataset['query_namespace'] or row['feature_id'] not in queries:
                fail('biological_context.chemical_identifications', 'query outside comparison namespace/axes')


def validate_workspace(dataset, outputs, profiles, metadata, plans, context, report_settings=None):
    """Shared direct/loaded binding validation, with no diagnostic execution."""
    from .profiles import ProfileData
    from .diagnostics import SampleMetadata
    validate_identity(dataset)
    if not isinstance(outputs, (list, tuple)) or not outputs or any(
            not isinstance(o, ComparisonInput) for o in outputs):
        fail('outputs', 'expected nonempty list of validated ComparisonInput objects')
    if len({o.output_id for o in outputs}) != len(outputs):
        fail('outputs', 'duplicate output IDs')
    if report_settings is not None:
        from .browser import ReportSettings
        if not isinstance(report_settings, ReportSettings):
            fail('report_settings', 'expected validated ReportSettings')
        report_settings.presentation.validate_binding(outputs)
    if profiles is not None:
        if not isinstance(profiles, ProfileData):
            fail('profiles', 'expected validated ProfileData')
        profiles.validate_binding(dataset, outputs)
    if metadata is not None:
        if not isinstance(metadata, SampleMetadata):
            fail('sample_metadata', 'expected validated SampleMetadata')
        metadata.validate_binding(dataset, outputs)
    if not isinstance(plans, (list, tuple)):
        fail('pair_diagnostic_plans', 'expected explicit list')
    seen = set()
    for plan in plans:
        if not isinstance(plan, PairDiagnosticPlan):
            fail('pair_diagnostic_plans', 'expected validated PairDiagnosticPlan')
        if plan.request_id in seen:
            fail('pair_diagnostic_plans.request_id', 'duplicate request ID')
        seen.add(plan.request_id)
        plan.validate_binding(outputs, profiles, metadata)
    if context is not None:
        if not isinstance(context, BiologicalContext):
            fail('biological_context', 'expected validated BiologicalContext')
        context.validate_binding(dataset, outputs)
    return tuple(plans)

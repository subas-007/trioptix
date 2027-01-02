/**
 * The model registry (Spec §11.2): one entry per resource drives its list, detail and form.
 * Labels are functions so they follow the active locale.
 */
import { m } from '#lib/paraglide/messages.js';
import type { Choice } from '#lib/types.ts';
import { asLabel } from './case.ts';

export type FieldKind =
	| 'text'
	| 'email'
	| 'password'
	| 'textarea'
	| 'select'
	| 'fk'
	| 'm2m'
	| 'checkbox'
	| 'number'
	| 'date'
	| 'codenames'
	| 'references'
	/** Vendor review evidence: kind, reference, valid until (release 2). */
	| 'evidenceRefs'
	/** A list of fixed options (a custom multi-select field). */
	| 'multiselect'
	| 'url';

export interface FieldDef {
	name: string;
	label: () => string;
	kind: FieldKind;
	required?: boolean;
	/** fk / m2m: the registry key whose endpoint lists the options. */
	target?: UrlModel;
	/** select: the choice endpoint, e.g. `perimeters/lc_status`. */
	choices?: string;
	/** Only on create (e.g. a user's initial password). */
	createOnly?: boolean;
	/** Only on edit. */
	editOnly?: boolean;
	hint?: () => string;
	maxLength?: number;
	/** The API accepts null (role assignment's user / user group; an integer choice like priority). */
	nullable?: boolean;
	/** A cleared choice is sent as "" (a text choice the API allows blank, like effort). */
	blank?: boolean;
	/** Extra query for the options endpoint, e.g. `content_type=DO`. */
	optionsQuery?: string;
	/** A member of a JSON object field, e.g. `['cost', 'build']` (sent as `{cost: {build, run}}`). */
	path?: [string, string];
	/**
	 * How a `path` member sits in its JSON field: `objective` → `{objectives: {m: {value, is_enabled}}}`
	 * (a select of the display scale), `hours` → `{objectives: {m: {value: seconds}}}` (typed in hours).
	 */
	shape?: 'objective' | 'hours';
	/** Shown (and sent) only while another field has this value, e.g. objectives for primary assets. */
	showIf?: { field: string; equals: string };
	/** fk: fields of the same name filled in from the chosen row while still empty (FR-CTL-02). */
	fills?: string[];
	/** Release 2 form schema: an example in the empty input. */
	placeholder?: string;
	/** select / multiselect with fixed options (custom fields) instead of a `choices` endpoint. */
	options?: Choice[];
	/** Pattern and bounds: length for text, value for numbers, count for lists. */
	rule?: { regex?: string; min?: number; max?: number; message?: string };
	/** A custom field of the module's form: its id and type. */
	custom?: { id: string; type: string };
}

export type ColumnKind =
	| 'text'
	| 'fk'
	| 'm2m'
	| 'bool'
	| 'date'
	| 'day'
	| 'percent'
	| 'choice'
	| 'codenames'
	| 'link'
	| 'cost'
	/** `{name: 0-4}` labelled through `choices` (the display scale). */
	| 'objectives'
	/** `{objectives: {rpo|rto|mtd: {value: seconds}}}` as durations. */
	| 'duration'
	/** Vulnerability references with their CVE / KEV flags. */
	| 'references'
	| 'evidenceRefs'
	/** A labelled risk level chip (`risk_levels.<stage>`); `field` is a dotted path. */
	| 'risk'
	/** Values labelled through `options` (custom select / multi-select fields). */
	| 'option';

export interface ColumnDef {
	field: string;
	label: () => string;
	kind?: ColumnKind;
	/** Ordering key the API accepts; absent = not sortable. */
	sort?: string;
	choices?: string;
	/** A boolean field of the row; when true the cell shows as a warning, with its label as text. */
	danger?: { field: string; label: () => string };
	/** `option` columns: the labels of the values. */
	options?: Choice[];
}

/** A table of related objects on a detail page (Spec §11.2 DetailView). */
export interface RelatedDef {
	id: string;
	title: () => string;
	empty: () => string;
	/** API endpoint listing them, filtered by `param=<this object's id>`. */
	endpoint: string;
	param: string;
	columns: ColumnDef[];
	/** The page each row opens. */
	href: string;
	/** The feature flag of the module these rows belong to: no table while it is off. */
	flag?: string;
}

export interface FilterDef {
	field: string;
	label: () => string;
	kind: 'choice' | 'fk' | 'bool' | 'text';
	choices?: string;
	target?: UrlModel;
	/** fk options from an endpoint that is not a registry resource (labels from `name`). */
	endpoint?: string;
	/** Set only by a link from another page (the dashboard's heatmap): no control in the toolbar,
	 * but applied and shown as a chip like any other filter. */
	hidden?: boolean;
	/** The URL parameter holding the chip's readable text, for a value people can't read. */
	shownAs?: string;
}

export interface ModelDef {
	urlModel: UrlModel;
	/** API path under /api, no slashes. */
	endpoint: string;
	/** Django model name, for permission codenames (`view_<model>`). */
	model: string;
	singular: () => string;
	plural: () => string;
	/** The field that names an object; folders ask for it to be typed before delete. */
	nameField: string;
	columns: ColumnDef[];
	detail: ColumnDef[];
	fields: FieldDef[];
	filters: FilterDef[];
	search: boolean;
	defaultOrdering?: string;
	/** Typing the name is required to delete (folders, §11.4). */
	confirmByName?: boolean;
	/** Builtin rows are read-only in the UI as in the API. */
	builtinReadOnly?: boolean;
	/** Users: deactivate/activate actions; no delete of self. */
	activation?: boolean;
	/** User groups: the members table. */
	members?: boolean;
	/** Rows a library created are read-only, as in the API (FR-LIB-04, LG-05). */
	libraryReadOnly?: boolean;
	/** Objects that only come from libraries: no Add (frameworks, risk matrices). */
	noCreate?: boolean;
	/** The API names objects `ref_id - name` (referential objects' `__str__`). */
	refName?: boolean;
	/** Frameworks: the requirement tree. */
	tree?: boolean;
	/** Risk matrices: the probability × impact grid. */
	matrix?: boolean;
	/** A "Duplicate" action (`POST /{id}/duplicate/`). */
	duplicate?: boolean;
	/** Evidences: the revisions table, downloads and the upload form. */
	revisions?: boolean;
	related?: RelatedDef[];
	/**
	 * Rows are managed on another page (assignments, on their audit): the list links each row there
	 * with an "Open" action, and has no Add, Edit, Delete or detail page of its own.
	 */
	openAt?: (row: Record<string, unknown>) => string;
	/**
	 * Workflow actions (release 2): header buttons for the actions the API lists in
	 * `permissions.actions`, each a `POST /{id}/{action}/`; `note` asks for a justification first, `confirm` for a yes.
	 */
	workflow?: Record<
		string,
		{ label: () => string; primary?: boolean; note?: () => string; confirm?: () => string }
	>;
	/** Incidents: the timeline of entries and the form to add one. */
	timeline?: boolean;
	/** R3-2 quick forms: the questions editor, the Send panel and what was sent. */
	questionnaire?: boolean;
	/** R3-3: a part of an EBIOS RM study; its detail page links back to the study. */
	studyPart?: boolean;
	/** R3-4: tickets in Jira or ServiceNow, opened from the detail page; the API's target type. */
	tickets?: 'applied_control' | 'finding' | 'incident';
	/** Query values every list call carries and every create sends (policies: category=policy). */
	fixed?: Record<string, string>;
	/** P1-2: a line under the heading that explains the object (an enclave says who sees its records). */
	notice?: (obj: Record<string, unknown>) => string | null;
	/** Set once a form definition is applied (formSchema.applySchema): `<module>:<version>`. */
	schemaVersion?: string;
}

const created: ColumnDef = {
	field: 'created_at',
	label: () => m.f_created_at(),
	kind: 'date',
	sort: 'created_at'
};
const updated: ColumnDef = { field: 'updated_at', label: () => m.f_updated_at(), kind: 'date' };
const refId: ColumnDef = { field: 'ref_id', label: () => m.f_ref_id(), sort: 'ref_id' };
const nameCol: ColumnDef = { field: 'name', label: () => m.f_name(), sort: 'name' };
const library: ColumnDef = { field: 'library', label: () => m.f_library(), kind: 'fk' };
const libraryFilter: FilterDef = {
	field: 'library',
	label: () => m.f_library(),
	kind: 'fk',
	endpoint: 'loaded-libraries'
};
const domainFilter: FilterDef = { field: 'folder', label: () => m.f_folder(), kind: 'fk', target: 'folders' };
/** An applied-control choice column / field, with its `applied-controls/<field>` choice endpoint. */
function ctlChoice(field: string, label: () => string, sort?: string): ColumnDef {
	return { field, label, kind: 'choice', choices: `applied-controls/${field}`, sort };
}
const overdueFlag = { field: 'is_overdue', label: () => m.overdue_marker() };
const expiredFlag = { field: 'is_expired', label: () => m.expired_marker() };
/** Integer choices are nullable and text choices blank; status left empty keeps the API default. */
const CTL_SELECT: Record<string, Partial<FieldDef>> = {
	priority: { nullable: true },
	control_impact: { nullable: true },
	effort: { blank: true },
	category: { blank: true },
	csf_function: { blank: true }
};
function ctlSelect(name: string, label: () => string): FieldDef {
	return { name, label, kind: 'select', choices: `applied-controls/${name}`, ...CTL_SELECT[name] };
}
/** Local reference controls and threats live in a domain (OQ-21). */
const domainField: FieldDef = {
	name: 'folder',
	label: () => m.f_folder(),
	kind: 'fk',
	target: 'folders',
	required: true,
	optionsQuery: 'content_type=DO'
};
/** P1-2: records the API also keeps in an enclave (ADR-0009): a domain or an enclave. */
const recordFolderField: FieldDef = { ...domainField, optionsQuery: 'content_type__in=DO,EN' };
const referentialDetail: ColumnDef[] = [
	{ field: 'ref_id', label: () => m.f_ref_id() },
	{ field: 'name', label: () => m.f_name() },
	{ field: 'description', label: () => m.f_description() },
	{ field: 'annotation', label: () => m.f_annotation() },
	{ field: 'urn', label: () => m.f_urn() },
	{ field: 'provider', label: () => m.f_provider() },
	{ field: 'library', label: () => m.f_library(), kind: 'fk' },
	{ field: 'folder', label: () => m.f_folder(), kind: 'fk' }
];
const referentialFields: FieldDef[] = [
	{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 255 },
	{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
	{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
	{ name: 'annotation', label: () => m.f_annotation(), kind: 'textarea' },
	domainField
];

export const URL_MODELS = [
	'folders',
	'perimeters',
	'users',
	'user-groups',
	'teams',
	'roles',
	'role-assignments',
	'filtering-labels',
	'frameworks',
	'reference-controls',
	'threats',
	'risk-matrices',
	'requirement-mapping-sets',
	'compliance-assessments',
	'requirement-assignments',
	'applied-controls',
	'policies',
	'evidences',
	'assets',
	'vulnerabilities',
	'patches',
	'threat-intel',
	'vendors',
	'vendor-reviews',
	'vendor-findings',
	'questionnaires',
	'risk-assessments',
	'risk-scenarios',
	'business-impact-analyses',
	'asset-assessments',
	'ebios-studies',
	'feared-events',
	'ro-to',
	'stakeholders',
	'strategic-scenarios',
	'operational-scenarios',
	'risk-acceptances',
	'security-exceptions',
	'incidents',
	'findings-assessments',
	'findings',
	'campaigns'
] as const;

export type UrlModel = (typeof URL_MODELS)[number];

/** Security objectives (Spec §6.7), in their stored order. */
export const OBJECTIVES = [
	'confidentiality',
	'integrity',
	'availability',
	'proof',
	'authenticity',
	'privacy',
	'safety'
] as const;
export const OBJECTIVE_LABELS: Record<(typeof OBJECTIVES)[number], () => string> = {
	confidentiality: () => m.obj_confidentiality(),
	integrity: () => m.obj_integrity(),
	availability: () => m.obj_availability(),
	proof: () => m.obj_proof(),
	authenticity: () => m.obj_authenticity(),
	privacy: () => m.obj_privacy(),
	safety: () => m.obj_safety()
};
export const DRO_LABELS: Record<'rpo' | 'rto' | 'mtd', () => string> = {
	rpo: () => m.f_rpo(),
	rto: () => m.f_rto(),
	mtd: () => m.f_mtd()
};

/**
 * R3-3: an EBIOS RM study part (feared event, risk origin, stakeholder, scenario). They share the
 * name, the study, "selected" and the justification; the study page lists and adds them.
 */
function studyPart(spec: {
	urlModel: UrlModel;
	model: string;
	singular: () => string;
	plural: () => string;
	nameLabel?: () => string;
	columns: ColumnDef[];
	fields: FieldDef[];
}): ModelDef {
	const name = spec.nameLabel ?? (() => m.f_name());
	return {
		urlModel: spec.urlModel,
		endpoint: spec.urlModel,
		model: spec.model,
		singular: spec.singular,
		plural: spec.plural,
		nameField: 'name',
		columns: [
			refId,
			{ ...nameCol, label: name },
			...spec.columns,
			{ field: 'is_selected', label: () => m.eb_selected(), kind: 'bool' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: name },
			{ field: 'study', label: () => asLabel(m.model_ebiosstudy()), kind: 'fk' },
			...spec.columns,
			{ field: 'is_selected', label: () => m.eb_selected(), kind: 'bool' },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'justification', label: () => m.f_justification() },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: name, kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{
				name: 'study',
				label: () => asLabel(m.model_ebiosstudy()),
				kind: 'fk',
				target: 'ebios-studies',
				required: true,
				createOnly: true
			},
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			...spec.fields,
			{
				name: 'is_selected',
				label: () => m.eb_selected(),
				kind: 'checkbox',
				hint: () => m.eb_selected_hint()
			},
			{ name: 'justification', label: () => m.f_justification(), kind: 'textarea' }
		],
		filters: [
			{ field: 'study', label: () => asLabel(m.model_ebiosstudy()), kind: 'fk', target: 'ebios-studies' }
		],
		search: true,
		defaultOrdering: 'ref_id',
		studyPart: true
	};
}

const appliedControls: ModelDef = {
	urlModel: 'applied-controls',
	endpoint: 'applied-controls',
	tickets: 'applied_control',
	model: 'appliedcontrol',
	singular: () => m.model_appliedcontrol(),
	plural: () => m.model_appliedcontrol_plural(),
	nameField: 'name',
	columns: [
		refId,
		nameCol,
		ctlChoice('status', () => m.f_status(), 'status'),
		ctlChoice('priority', () => m.f_priority(), 'priority'),
		{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
		{ field: 'eta', label: () => m.f_eta(), kind: 'day', sort: 'eta', danger: overdueFlag },
		ctlChoice('category', () => m.f_category(), 'category'),
		{
			field: 'requirements_count',
			label: () => m.f_linked_requirements(),
			sort: 'requirements_count'
		}
	],
	detail: [
		{ field: 'ref_id', label: () => m.f_ref_id() },
		{ field: 'name', label: () => m.f_name() },
		{ field: 'description', label: () => m.f_description() },
		{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
		{ field: 'reference_control', label: () => m.f_reference_control(), kind: 'fk' },
		ctlChoice('status', () => m.f_status()),
		ctlChoice('category', () => m.f_category()),
		ctlChoice('csf_function', () => m.f_csf_function()),
		ctlChoice('priority', () => m.f_priority()),
		ctlChoice('effort', () => m.f_effort()),
		ctlChoice('control_impact', () => m.f_control_impact()),
		{
			field: 'quadrant',
			label: () => m.f_quadrant(),
			kind: 'choice',
			choices: 'applied-controls/quadrant'
		},
		{ field: 'eta', label: () => m.f_eta(), kind: 'day', danger: overdueFlag },
		{ field: 'start_date', label: () => m.f_start_date(), kind: 'day' },
		{ field: 'expiry_date', label: () => m.f_expiry_date(), kind: 'day' },
		{ field: 'progress_field', label: () => m.f_progress_field(), kind: 'percent' },
		{ field: 'cost', label: () => m.f_cost(), kind: 'cost' },
		{ field: 'link', label: () => m.f_link(), kind: 'link' },
		{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
		{ field: 'owner_teams', label: () => m.f_owner_teams(), kind: 'm2m' },
		{ field: 'evidences', label: () => m.f_evidences(), kind: 'm2m' },
		{ field: 'filtering_labels', label: () => m.f_filtering_labels(), kind: 'm2m' },
		{ field: 'observation', label: () => m.f_observation() },
		created,
		updated
	],
	fields: [
		{ name: 'name', label: () => m.f_name(), kind: 'text', maxLength: 200 },
		{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
		{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
		recordFolderField,
		{
			name: 'reference_control',
			label: () => m.f_reference_control(),
			kind: 'fk',
			target: 'reference-controls',
			nullable: true,
			hint: () => m.hint_reference_control(),
			fills: ['name', 'category', 'csf_function']
		},
		ctlSelect('category', () => m.f_category()),
		ctlSelect('csf_function', () => m.f_csf_function()),
		ctlSelect('status', () => m.f_status()),
		ctlSelect('priority', () => m.f_priority()),
		ctlSelect('effort', () => m.f_effort()),
		ctlSelect('control_impact', () => m.f_control_impact()),
		{ name: 'eta', label: () => m.f_eta(), kind: 'date' },
		{ name: 'start_date', label: () => m.f_start_date(), kind: 'date' },
		{ name: 'expiry_date', label: () => m.f_expiry_date(), kind: 'date' },
		{
			name: 'progress_field',
			label: () => m.f_progress_field(),
			kind: 'number',
			hint: () => m.hint_progress()
		},
		{
			name: 'cost_build',
			label: () => m.f_cost_build(),
			kind: 'number',
			path: ['cost', 'build'],
			hint: () => m.hint_cost()
		},
		{
			name: 'cost_run',
			label: () => m.f_cost_run(),
			kind: 'number',
			path: ['cost', 'run'],
			hint: () => m.hint_cost()
		},
		{ name: 'link', label: () => m.f_link(), kind: 'text', maxLength: 2048, hint: () => m.hint_link() },
		{ name: 'owner', label: () => m.f_owner(), kind: 'm2m', target: 'users' },
		{ name: 'owner_teams', label: () => m.f_owner_teams(), kind: 'm2m', target: 'teams' },
		{ name: 'evidences', label: () => m.f_evidences(), kind: 'm2m', target: 'evidences' },
		{
			name: 'filtering_labels',
			label: () => m.f_filtering_labels(),
			kind: 'm2m',
			target: 'filtering-labels'
		},
		{ name: 'observation', label: () => m.f_observation(), kind: 'textarea' }
	],
	filters: [
		domainFilter,
		{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'applied-controls/status' },
		{
			field: 'priority',
			label: () => m.f_priority(),
			kind: 'choice',
			choices: 'applied-controls/priority'
		},
		{
			field: 'quadrant',
			label: () => m.f_quadrant(),
			kind: 'choice',
			choices: 'applied-controls/quadrant'
		},
		{
			field: 'category',
			label: () => m.f_category(),
			kind: 'choice',
			choices: 'applied-controls/category'
		},
		{ field: 'overdue', label: () => m.f_overdue(), kind: 'bool' },
		{ field: 'upcoming', label: () => m.f_upcoming(), kind: 'bool' }
	],
	search: true,
	defaultOrdering: 'ref_id',
	duplicate: true,
	related: [
		{
			id: 'requirements',
			flag: 'compliance',
			title: () => m.related_requirements(),
			empty: () => m.related_empty(),
			endpoint: 'requirement-assessments',
			param: 'applied_controls',
			href: '/requirement-assessments',
			columns: [
				{ field: 'ref_id', label: () => m.f_ref_id() },
				{ field: 'name', label: () => m.f_name() },
				{ field: 'compliance_assessment', label: () => m.f_audit(), kind: 'fk' },
				{
					field: 'result',
					label: () => m.f_result(),
					kind: 'choice',
					choices: 'requirement-assessments/result'
				}
			]
		},
		{
			// Existing or additional, in one list (UAT-CTL-06).
			id: 'scenarios',
			flag: 'risk',
			title: () => m.related_scenarios(),
			empty: () => m.related_scenarios_empty(),
			endpoint: 'risk-scenarios',
			param: 'control',
			href: '/risk-scenarios',
			columns: [
				refId,
				nameCol,
				{ field: 'risk_assessment', label: () => m.f_risk_assessment(), kind: 'fk' },
				{
					field: 'treatment',
					label: () => m.f_treatment(),
					kind: 'choice',
					choices: 'risk-scenarios/treatment'
				}
			]
		}
	]
};

/** R2-6: policies are applied controls of category policy, with their own list and pages. */
function policiesOf(base: ModelDef): ModelDef {
	return {
		...base,
		urlModel: 'policies',
		singular: () => m.model_policy(),
		plural: () => m.model_policy_plural(),
		fixed: { category: 'policy' },
		columns: base.columns.filter((c) => c.field !== 'category'),
		detail: base.detail.filter((c) => c.field !== 'category'),
		fields: base.fields.filter((f) => f.name !== 'category'),
		filters: base.filters.filter((f) => f.field !== 'category')
	};
}

export const REGISTRY: Record<UrlModel, ModelDef> = {
	folders: {
		urlModel: 'folders',
		endpoint: 'folders',
		model: 'folder',
		singular: () => m.model_folder(),
		plural: () => m.model_folder_plural(),
		nameField: 'name',
		columns: [
			{ field: 'name', label: () => m.f_name(), sort: 'name' },
			{
				field: 'content_type',
				label: () => m.f_content_type(),
				kind: 'choice',
				choices: 'folders/content_type'
			},
			{ field: 'description', label: () => m.f_description() },
			{ field: 'parent_folder', label: () => m.f_parent_folder(), kind: 'fk' },
			created
		],
		detail: [
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{
				field: 'content_type',
				label: () => m.f_content_type(),
				kind: 'choice',
				choices: 'folders/content_type'
			},
			{ field: 'parent_folder', label: () => m.f_parent_folder(), kind: 'fk' },
			{ field: 'builtin', label: () => m.f_builtin(), kind: 'bool' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ name: 'parent_folder', label: () => m.f_parent_folder(), kind: 'fk', target: 'folders' },
			{
				name: 'content_type',
				label: () => m.f_content_type(),
				kind: 'select',
				createOnly: true,
				options: [
					{ value: 'DO', label: m.folder_type_domain() },
					{ value: 'EN', label: m.folder_type_enclave() }
				],
				hint: () => m.folder_type_hint()
			}
		],
		filters: [],
		search: true,
		defaultOrdering: 'name',
		confirmByName: true,
		builtinReadOnly: true,
		notice: (obj) => (obj.content_type === 'EN' ? m.folder_enclave_notice() : null)
	},
	perimeters: {
		urlModel: 'perimeters',
		endpoint: 'perimeters',
		model: 'perimeter',
		singular: () => m.model_perimeter(),
		plural: () => m.model_perimeter_plural(),
		nameField: 'name',
		columns: [
			{ field: 'ref_id', label: () => m.f_ref_id(), sort: 'ref_id' },
			{ field: 'name', label: () => m.f_name(), sort: 'name' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{
				field: 'lc_status',
				label: () => m.f_lc_status(),
				kind: 'choice',
				choices: 'perimeters/lc_status',
				sort: 'lc_status'
			},
			{ field: 'filtering_labels', label: () => m.f_filtering_labels(), kind: 'm2m' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'lc_status', label: () => m.f_lc_status(), kind: 'choice', choices: 'perimeters/lc_status' },
			{ field: 'filtering_labels', label: () => m.f_filtering_labels(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ name: 'folder', label: () => m.f_folder(), kind: 'fk', target: 'folders', required: true },
			{ name: 'lc_status', label: () => m.f_lc_status(), kind: 'select', choices: 'perimeters/lc_status' },
			{
				name: 'filtering_labels',
				label: () => m.f_filtering_labels(),
				kind: 'm2m',
				target: 'filtering-labels'
			}
		],
		filters: [
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk', target: 'folders' },
			{ field: 'lc_status', label: () => m.f_lc_status(), kind: 'choice', choices: 'perimeters/lc_status' }
		],
		search: true,
		defaultOrdering: 'ref_id'
	},
	users: {
		urlModel: 'users',
		endpoint: 'users',
		model: 'user',
		singular: () => m.model_user(),
		plural: () => m.model_user_plural(),
		nameField: 'email',
		columns: [
			{ field: 'email', label: () => m.f_email(), sort: 'email' },
			{ field: 'first_name', label: () => m.f_first_name() },
			{ field: 'last_name', label: () => m.f_last_name(), sort: 'last_name' },
			{ field: 'is_active', label: () => m.f_is_active(), kind: 'bool' },
			{ field: 'user_groups', label: () => m.f_user_groups(), kind: 'm2m' }
		],
		detail: [
			{ field: 'email', label: () => m.f_email() },
			{ field: 'first_name', label: () => m.f_first_name() },
			{ field: 'last_name', label: () => m.f_last_name() },
			{ field: 'is_active', label: () => m.f_is_active(), kind: 'bool' },
			{ field: 'user_groups', label: () => m.f_user_groups(), kind: 'm2m' },
			{ field: 'last_login', label: () => m.f_last_login(), kind: 'date' }
		],
		fields: [
			{ name: 'email', label: () => m.f_email(), kind: 'email', required: true },
			{ name: 'first_name', label: () => m.f_first_name(), kind: 'text', maxLength: 150 },
			{ name: 'last_name', label: () => m.f_last_name(), kind: 'text', maxLength: 150 },
			{
				name: 'password',
				label: () => m.password(),
				kind: 'password',
				createOnly: true,
				hint: () => m.password_rules()
			}
		],
		filters: [{ field: 'is_active', label: () => m.f_is_active(), kind: 'bool' }],
		search: true,
		defaultOrdering: 'email',
		activation: true
	},
	'user-groups': {
		urlModel: 'user-groups',
		endpoint: 'user-groups',
		model: 'usergroup',
		singular: () => m.model_usergroup(),
		plural: () => m.model_usergroup_plural(),
		nameField: 'name',
		columns: [
			{ field: 'name', label: () => m.f_name(), sort: 'name' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'builtin', label: () => m.f_builtin(), kind: 'bool' }
		],
		detail: [
			{ field: 'name', label: () => m.f_name() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'builtin', label: () => m.f_builtin(), kind: 'bool' },
			created
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'folder', label: () => m.f_folder(), kind: 'fk', target: 'folders', required: true }
		],
		filters: [
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk', target: 'folders' },
			{ field: 'builtin', label: () => m.f_builtin(), kind: 'bool' }
		],
		search: true,
		defaultOrdering: 'name',
		builtinReadOnly: true,
		members: true
	},
	// R2-2: named sets of people used as assignees and owners; membership grants nothing alone.
	teams: {
		urlModel: 'teams',
		endpoint: 'teams',
		model: 'team',
		singular: () => m.model_team(),
		plural: () => m.model_team_plural(),
		nameField: 'name',
		columns: [
			{ field: 'name', label: () => m.f_name(), sort: 'name' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'members', label: () => m.f_members(), kind: 'm2m' }
		],
		detail: [
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'members', label: () => m.f_members(), kind: 'm2m' },
			created
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			domainField,
			{ name: 'members', label: () => m.f_members(), kind: 'm2m', target: 'users' }
		],
		filters: [domainFilter, { field: 'members', label: () => m.f_members(), kind: 'fk', target: 'users' }],
		search: true,
		defaultOrdering: 'name'
	},
	roles: {
		urlModel: 'roles',
		endpoint: 'roles',
		model: 'role',
		singular: () => m.model_role(),
		plural: () => m.model_role_plural(),
		nameField: 'name',
		columns: [
			{ field: 'name', label: () => m.f_name(), sort: 'name' },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'builtin', label: () => m.f_builtin(), kind: 'bool' }
		],
		detail: [
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'builtin', label: () => m.f_builtin(), kind: 'bool' },
			{ field: 'permission_codenames', label: () => m.f_permissions(), kind: 'codenames' }
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ name: 'permission_codenames', label: () => m.f_permissions(), kind: 'codenames' }
		],
		filters: [],
		search: true,
		defaultOrdering: 'name',
		builtinReadOnly: true
	},
	'role-assignments': {
		urlModel: 'role-assignments',
		endpoint: 'role-assignments',
		model: 'roleassignment',
		singular: () => m.model_roleassignment(),
		plural: () => m.model_roleassignment_plural(),
		nameField: 'role',
		columns: [
			{ field: 'role', label: () => m.f_role(), kind: 'fk' },
			{ field: 'user', label: () => m.f_user(), kind: 'fk' },
			{ field: 'user_group', label: () => m.f_user_group(), kind: 'fk' },
			{ field: 'perimeter_folders', label: () => m.f_perimeter_folders(), kind: 'm2m' },
			{ field: 'is_recursive', label: () => m.f_is_recursive(), kind: 'bool' }
		],
		detail: [
			{ field: 'role', label: () => m.f_role(), kind: 'fk' },
			{ field: 'user', label: () => m.f_user(), kind: 'fk' },
			{ field: 'user_group', label: () => m.f_user_group(), kind: 'fk' },
			{ field: 'perimeter_folders', label: () => m.f_perimeter_folders(), kind: 'm2m' },
			{ field: 'is_recursive', label: () => m.f_is_recursive(), kind: 'bool' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'builtin', label: () => m.f_builtin(), kind: 'bool' },
			created
		],
		fields: [
			{ name: 'role', label: () => m.f_role(), kind: 'fk', target: 'roles', required: true },
			{ name: 'user', label: () => m.f_user(), kind: 'fk', target: 'users', nullable: true },
			{
				name: 'user_group',
				label: () => m.f_user_group(),
				kind: 'fk',
				target: 'user-groups',
				nullable: true
			},
			{
				name: 'perimeter_folders',
				label: () => m.f_perimeter_folders(),
				kind: 'm2m',
				target: 'folders',
				required: true
			},
			{ name: 'is_recursive', label: () => m.f_is_recursive(), kind: 'checkbox' },
			{ name: 'folder', label: () => m.f_folder(), kind: 'fk', target: 'folders', required: true }
		],
		filters: [
			{ field: 'role', label: () => m.f_role(), kind: 'fk', target: 'roles' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk', target: 'folders' }
		],
		search: false,
		builtinReadOnly: true
	},
	'filtering-labels': {
		urlModel: 'filtering-labels',
		endpoint: 'filtering-labels',
		model: 'filteringlabel',
		singular: () => m.model_filteringlabel(),
		plural: () => m.model_filteringlabel_plural(),
		nameField: 'label',
		columns: [{ field: 'label', label: () => m.f_label(), sort: 'label' }, created],
		detail: [{ field: 'label', label: () => m.f_label() }, created, updated],
		fields: [{ name: 'label', label: () => m.f_label(), kind: 'text', required: true, maxLength: 36 }],
		filters: [],
		search: true,
		defaultOrdering: 'label'
	},
	frameworks: {
		urlModel: 'frameworks',
		endpoint: 'frameworks',
		model: 'framework',
		singular: () => m.model_framework(),
		plural: () => m.model_framework_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'requirements_count', label: () => m.f_requirements_count() },
			library
		],
		detail: [
			...referentialDetail.filter((c) => c.field !== 'folder'),
			{ field: 'min_score', label: () => m.f_min_score() },
			{ field: 'max_score', label: () => m.f_max_score() },
			{ field: 'requirements_count', label: () => m.f_requirements_count() }
		],
		fields: [],
		filters: [libraryFilter],
		search: true,
		defaultOrdering: 'name',
		libraryReadOnly: true,
		noCreate: true,
		refName: true,
		tree: true
	},
	'reference-controls': {
		urlModel: 'reference-controls',
		endpoint: 'reference-controls',
		model: 'referencecontrol',
		singular: () => m.model_referencecontrol(),
		plural: () => m.model_referencecontrol_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{
				field: 'category',
				label: () => m.f_category(),
				kind: 'choice',
				choices: 'reference-controls/category'
			},
			{
				field: 'csf_function',
				label: () => m.f_csf_function(),
				kind: 'choice',
				choices: 'reference-controls/csf_function'
			},
			library,
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' }
		],
		detail: [
			...referentialDetail,
			{
				field: 'category',
				label: () => m.f_category(),
				kind: 'choice',
				choices: 'reference-controls/category'
			},
			{
				field: 'csf_function',
				label: () => m.f_csf_function(),
				kind: 'choice',
				choices: 'reference-controls/csf_function'
			},
			{ field: 'typical_evidence', label: () => m.f_typical_evidence() },
			created,
			updated
		],
		fields: [
			...referentialFields,
			{
				name: 'category',
				label: () => m.f_category(),
				kind: 'select',
				choices: 'reference-controls/category'
			},
			{
				name: 'csf_function',
				label: () => m.f_csf_function(),
				kind: 'select',
				choices: 'reference-controls/csf_function'
			},
			{ name: 'typical_evidence', label: () => m.f_typical_evidence(), kind: 'textarea' }
		],
		filters: [
			domainFilter,
			libraryFilter,
			{
				field: 'category',
				label: () => m.f_category(),
				kind: 'choice',
				choices: 'reference-controls/category'
			},
			{
				field: 'csf_function',
				label: () => m.f_csf_function(),
				kind: 'choice',
				choices: 'reference-controls/csf_function'
			}
		],
		search: true,
		defaultOrdering: 'ref_id',
		libraryReadOnly: true,
		refName: true
	},
	threats: {
		urlModel: 'threats',
		endpoint: 'threats',
		model: 'threat',
		singular: () => m.model_threat(),
		plural: () => m.model_threat_plural(),
		nameField: 'name',
		columns: [refId, nameCol, library, { field: 'folder', label: () => m.f_folder(), kind: 'fk' }],
		detail: [...referentialDetail, created, updated],
		fields: referentialFields,
		filters: [domainFilter, libraryFilter],
		search: true,
		defaultOrdering: 'ref_id',
		libraryReadOnly: true,
		refName: true
	},
	'risk-matrices': {
		urlModel: 'risk-matrices',
		endpoint: 'risk-matrices',
		model: 'riskmatrix',
		singular: () => m.model_riskmatrix(),
		plural: () => m.model_riskmatrix_plural(),
		nameField: 'name',
		columns: [refId, nameCol, { field: 'is_enabled', label: () => m.f_is_enabled(), kind: 'bool' }, library],
		detail: [
			...referentialDetail.filter((c) => c.field !== 'folder'),
			{ field: 'is_enabled', label: () => m.f_is_enabled(), kind: 'bool' }
		],
		fields: [],
		filters: [libraryFilter],
		search: true,
		defaultOrdering: 'name',
		libraryReadOnly: true,
		noCreate: true,
		refName: true,
		matrix: true
	},
	// R2-5: links between two frameworks, loaded from libraries; audits infer results through them.
	'requirement-mapping-sets': {
		urlModel: 'requirement-mapping-sets',
		endpoint: 'requirement-mapping-sets',
		model: 'requirementmappingset',
		singular: () => m.model_requirementmappingset(),
		plural: () => m.model_requirementmappingset_plural(),
		nameField: 'name',
		columns: [
			nameCol,
			{ field: 'source_framework', label: () => m.f_source_framework(), kind: 'fk' },
			{ field: 'target_framework', label: () => m.f_target_framework(), kind: 'fk' },
			{ field: 'rules_count', label: () => m.f_rules_count() },
			library
		],
		detail: [
			...referentialDetail.filter((c) => c.field !== 'folder'),
			{ field: 'source_framework', label: () => m.f_source_framework(), kind: 'fk' },
			{ field: 'target_framework', label: () => m.f_target_framework(), kind: 'fk' },
			{ field: 'rules_count', label: () => m.f_rules_count() }
		],
		fields: [],
		filters: [libraryFilter],
		search: true,
		defaultOrdering: 'name',
		libraryReadOnly: true,
		noCreate: true
	},
	'compliance-assessments': {
		urlModel: 'compliance-assessments',
		endpoint: 'compliance-assessments',
		model: 'complianceassessment',
		singular: () => m.model_complianceassessment(),
		plural: () => m.model_complianceassessment_plural(),
		nameField: 'name',
		columns: [
			{ field: 'ref_id', label: () => m.f_ref_id(), sort: 'ref_id' },
			{ field: 'name', label: () => m.f_name(), sort: 'name' },
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
			{ field: 'framework', label: () => m.f_framework(), kind: 'fk' },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'compliance-assessments/status',
				sort: 'status'
			},
			{ field: 'progress', label: () => m.f_progress(), kind: 'percent' },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day', sort: 'due_date' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'compliance-assessments/status'
			},
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
			{ field: 'framework', label: () => m.f_framework(), kind: 'fk' },
			{ field: 'campaign', label: () => asLabel(m.model_campaign()), kind: 'fk' },
			{ field: 'version', label: () => m.f_version() },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' },
			{ field: 'eta', label: () => m.f_eta(), kind: 'day' },
			{ field: 'authors', label: () => m.f_authors(), kind: 'm2m' },
			{ field: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m' },
			{ field: 'is_locked', label: () => m.f_is_locked(), kind: 'bool' },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'observation', label: () => m.f_observation() }
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{
				name: 'version',
				label: () => m.f_version(),
				kind: 'text',
				maxLength: 100,
				hint: () => m.hint_version()
			},
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ name: 'perimeter', label: () => m.f_perimeter(), kind: 'fk', target: 'perimeters', required: true },
			{
				name: 'framework',
				label: () => m.f_framework(),
				kind: 'fk',
				target: 'frameworks',
				required: true,
				createOnly: true,
				hint: () => m.hint_framework_fixed()
			},
			{
				name: 'baseline',
				label: () => m.f_baseline(),
				kind: 'fk',
				target: 'compliance-assessments',
				createOnly: true,
				hint: () => m.hint_baseline()
			},
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'compliance-assessments/status' },
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date' },
			{ name: 'eta', label: () => m.f_eta(), kind: 'date' },
			{ name: 'authors', label: () => m.f_authors(), kind: 'm2m', target: 'users' },
			{ name: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m', target: 'users' },
			{ name: 'observation', label: () => m.f_observation(), kind: 'textarea', editOnly: true }
		],
		filters: [
			domainFilter,
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk', target: 'perimeters' },
			{ field: 'framework', label: () => m.f_framework(), kind: 'fk', target: 'frameworks' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'compliance-assessments/status' }
		],
		search: true,
		defaultOrdering: '-created_at'
	},
	// docs/12 Compliance · Assignments (OQ-25): every assignment the user may view, across audits.
	// They are created and moved through their states on the audit's assignments page.
	'requirement-assignments': {
		urlModel: 'requirement-assignments',
		endpoint: 'requirement-assignments',
		model: 'requirementassignment',
		singular: () => m.model_requirementassignment(),
		plural: () => m.model_requirementassignment_plural(),
		nameField: 'compliance_assessment',
		columns: [
			{
				field: 'compliance_assessment',
				label: () => m.f_audit(),
				kind: 'fk',
				sort: 'compliance_assessment__name'
			},
			{ field: 'framework', label: () => m.f_framework(), kind: 'fk' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'assignees', label: () => m.asg_assignees(), kind: 'm2m' },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'requirement-assignments/status',
				sort: 'status'
			},
			{ field: 'requirements_count', label: () => m.f_requirements_count() },
			{ field: 'progress', label: () => m.f_progress(), kind: 'percent' },
			{ field: 'updated_at', label: () => m.f_updated_at(), kind: 'date', sort: 'updated_at' }
		],
		detail: [],
		fields: [],
		filters: [
			domainFilter,
			{
				field: 'compliance_assessment',
				label: () => m.f_audit(),
				kind: 'fk',
				target: 'compliance-assessments'
			},
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'requirement-assignments/status'
			},
			{ field: 'assignees', label: () => m.asg_assignees(), kind: 'fk', target: 'users' }
		],
		search: true,
		defaultOrdering: '-updated_at',
		noCreate: true,
		openAt: (row) =>
			`/compliance-assessments/${String((row.compliance_assessment as { id?: unknown } | null)?.id ?? '')}/assignments`
	},
	'applied-controls': appliedControls,
	policies: policiesOf(appliedControls),
	evidences: {
		urlModel: 'evidences',
		endpoint: 'evidences',
		model: 'evidence',
		singular: () => m.model_evidence(),
		plural: () => m.model_evidence_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{
				field: 'effective_status',
				label: () => m.f_effective_status(),
				kind: 'choice',
				choices: 'evidences/status',
				danger: expiredFlag
			},
			{ field: 'expiry_date', label: () => m.f_expiry_date(), kind: 'day', sort: 'expiry_date' },
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{ field: 'revisions_count', label: () => m.f_revisions_count() }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'evidences/status' },
			{
				field: 'effective_status',
				label: () => m.f_effective_status(),
				kind: 'choice',
				choices: 'evidences/status',
				danger: expiredFlag
			},
			{ field: 'expiry_date', label: () => m.f_expiry_date(), kind: 'day' },
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{ field: 'filtering_labels', label: () => m.f_filtering_labels(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			recordFolderField,
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'evidences/status' },
			{ name: 'expiry_date', label: () => m.f_expiry_date(), kind: 'date' },
			{ name: 'owner', label: () => m.f_owner(), kind: 'm2m', target: 'users' },
			{
				name: 'filtering_labels',
				label: () => m.f_filtering_labels(),
				kind: 'm2m',
				target: 'filtering-labels'
			}
		],
		filters: [
			domainFilter,
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'evidences/status' },
			{ field: 'expired', label: () => m.f_expired(), kind: 'bool' },
			{ field: 'expiring', label: () => m.f_expiring(), kind: 'bool' }
		],
		search: true,
		defaultOrdering: 'ref_id',
		revisions: true
	},
	assets: {
		urlModel: 'assets',
		endpoint: 'assets',
		model: 'asset',
		singular: () => m.model_asset(),
		plural: () => m.model_asset_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'type', label: () => m.f_asset_type(), kind: 'choice', choices: 'assets/type', sort: 'type' },
			{
				field: 'criticality',
				label: () => m.f_criticality(),
				kind: 'choice',
				choices: 'assets/criticality',
				sort: 'criticality'
			},
			{ field: 'parent_assets', label: () => m.f_parent_assets(), kind: 'm2m' },
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'type', label: () => m.f_asset_type(), kind: 'choice', choices: 'assets/type' },
			{ field: 'criticality', label: () => m.f_criticality(), kind: 'choice', choices: 'assets/criticality' },
			{ field: 'parent_assets', label: () => m.f_parent_assets(), kind: 'm2m' },
			{ field: 'child_assets', label: () => m.f_child_assets(), kind: 'm2m' },
			{
				field: 'effective_security_objectives',
				label: () => m.f_security_objectives(),
				kind: 'objectives',
				choices: 'assets/security_objective_values'
			},
			{ field: 'disaster_recovery_objectives', label: () => m.f_dr_objectives(), kind: 'duration' },
			{ field: 'business_value', label: () => m.f_business_value() },
			{ field: 'reference_link', label: () => m.f_reference_link(), kind: 'link' },
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{ field: 'filtering_labels', label: () => m.f_filtering_labels(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			recordFolderField,
			{ name: 'type', label: () => m.f_asset_type(), kind: 'select', choices: 'assets/type', required: true },
			{
				name: 'criticality',
				label: () => m.f_criticality(),
				kind: 'select',
				choices: 'assets/criticality',
				nullable: true
			},
			{
				name: 'parent_assets',
				label: () => m.f_parent_assets(),
				kind: 'm2m',
				target: 'assets',
				hint: () => m.hint_parent_assets(),
				showIf: { field: 'type', equals: 'SP' }
			},
			...OBJECTIVES.map((name): FieldDef => ({
				name: `obj_${name}`,
				label: OBJECTIVE_LABELS[name],
				kind: 'select',
				choices: 'assets/security_objective_values',
				path: ['security_objectives', name],
				shape: 'objective',
				showIf: { field: 'type', equals: 'PR' },
				hint: name === 'confidentiality' ? () => m.hint_objectives() : undefined
			})),
			...(['rpo', 'rto', 'mtd'] as const).map((name): FieldDef => ({
				name: `dro_${name}`,
				label: DRO_LABELS[name],
				kind: 'number',
				path: ['disaster_recovery_objectives', name],
				shape: 'hours',
				hint: name === 'rpo' ? () => m.hint_dro() : undefined
			})),
			{ name: 'business_value', label: () => m.f_business_value(), kind: 'textarea' },
			{
				name: 'reference_link',
				label: () => m.f_reference_link(),
				kind: 'text',
				maxLength: 2048,
				hint: () => m.hint_link()
			},
			{ name: 'owner', label: () => m.f_owner(), kind: 'm2m', target: 'users' },
			{
				name: 'filtering_labels',
				label: () => m.f_filtering_labels(),
				kind: 'm2m',
				target: 'filtering-labels'
			}
		],
		filters: [
			domainFilter,
			{ field: 'type', label: () => m.f_asset_type(), kind: 'choice', choices: 'assets/type' },
			{ field: 'criticality', label: () => m.f_criticality(), kind: 'choice', choices: 'assets/criticality' }
		],
		search: true,
		defaultOrdering: 'ref_id',
		related: [
			{
				id: 'scenarios',
				flag: 'risk',
				title: () => m.model_riskscenario_plural(),
				empty: () => m.asset_no_scenarios(),
				endpoint: 'risk-scenarios',
				param: 'assets',
				columns: [
					refId,
					nameCol,
					{ field: 'risk_assessment', label: () => m.f_risk_assessment(), kind: 'fk' }
				],
				href: '/risk-scenarios'
			},
			{
				id: 'vulnerabilities',
				flag: 'vulnerabilities',
				title: () => m.model_vulnerability_plural(),
				empty: () => m.asset_no_vulnerabilities(),
				endpoint: 'vulnerabilities',
				param: 'assets',
				columns: [
					refId,
					nameCol,
					{
						field: 'severity',
						label: () => m.f_severity(),
						kind: 'choice',
						choices: 'vulnerabilities/severity'
					}
				],
				href: '/vulnerabilities'
			}
		]
	},
	vulnerabilities: {
		urlModel: 'vulnerabilities',
		endpoint: 'vulnerabilities',
		model: 'vulnerability',
		singular: () => m.model_vulnerability(),
		plural: () => m.model_vulnerability_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'vulnerabilities/status',
				sort: 'status'
			},
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'vulnerabilities/severity',
				sort: 'severity'
			},
			{ field: 'cvss_score', label: () => m.f_cvss_score(), sort: 'cvss_score' },
			{ field: 'references', label: () => m.f_references(), kind: 'references' },
			{ field: 'assets', label: () => m.model_asset_plural(), kind: 'm2m' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vulnerabilities/status' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'vulnerabilities/severity' },
			{ field: 'cvss_score', label: () => m.f_cvss_score() },
			{ field: 'detected_at', label: () => m.f_detected_at(), kind: 'day' },
			{ field: 'references', label: () => m.f_references(), kind: 'references' },
			{ field: 'assets', label: () => m.model_asset_plural(), kind: 'm2m' },
			{ field: 'applied_controls', label: () => m.model_appliedcontrol_plural(), kind: 'm2m' },
			{ field: 'filtering_labels', label: () => m.f_filtering_labels(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			recordFolderField,
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'vulnerabilities/status' },
			{ name: 'severity', label: () => m.f_severity(), kind: 'select', choices: 'vulnerabilities/severity' },
			{
				name: 'cvss_score',
				label: () => m.f_cvss_score(),
				kind: 'number',
				nullable: true,
				rule: { min: 0, max: 10 },
				placeholder: '7.5',
				hint: () => m.hint_cvss()
			},
			{ name: 'detected_at', label: () => m.f_detected_at(), kind: 'date', hint: () => m.hint_detected_at() },
			{
				name: 'references',
				label: () => m.f_references(),
				kind: 'references',
				hint: () => m.hint_references()
			},
			{ name: 'assets', label: () => m.model_asset_plural(), kind: 'm2m', target: 'assets' },
			{
				name: 'applied_controls',
				label: () => m.model_appliedcontrol_plural(),
				kind: 'm2m',
				target: 'applied-controls'
			},
			{
				name: 'filtering_labels',
				label: () => m.f_filtering_labels(),
				kind: 'm2m',
				target: 'filtering-labels'
			}
		],
		filters: [
			domainFilter,
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vulnerabilities/status' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'vulnerabilities/severity' }
		],
		search: true,
		defaultOrdering: 'ref_id'
	},
	patches: {
		urlModel: 'patches',
		endpoint: 'patches',
		model: 'patch',
		singular: () => m.model_patch(),
		plural: () => m.model_patch_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'vendor', label: () => m.f_vendor() },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'patches/status',
				sort: 'status'
			},
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'patches/severity',
				sort: 'severity'
			},
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day', sort: 'due_date' },
			{ field: 'assets', label: () => m.model_asset_plural(), kind: 'm2m' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'vendor', label: () => m.f_vendor() },
			{ field: 'product', label: () => m.f_product() },
			{ field: 'patch_id', label: () => m.f_patch_id() },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'patches/status' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'patches/severity' },
			{ field: 'release_date', label: () => m.f_release_date(), kind: 'day' },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' },
			{ field: 'deployed_date', label: () => m.f_deployed_date(), kind: 'day' },
			{ field: 'assets', label: () => m.model_asset_plural(), kind: 'm2m' },
			{ field: 'vulnerabilities', label: () => m.model_vulnerability_plural(), kind: 'm2m' },
			{ field: 'filtering_labels', label: () => m.f_filtering_labels(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			recordFolderField,
			{ name: 'vendor', label: () => m.f_vendor(), kind: 'text', maxLength: 200, placeholder: 'Microsoft' },
			{
				name: 'product',
				label: () => m.f_product(),
				kind: 'text',
				maxLength: 200,
				placeholder: 'Windows Server 2022'
			},
			{
				name: 'patch_id',
				label: () => m.f_patch_id(),
				kind: 'text',
				maxLength: 100,
				placeholder: 'KB5034441',
				hint: () => m.hint_patch_id()
			},
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'patches/status' },
			{ name: 'severity', label: () => m.f_severity(), kind: 'select', choices: 'patches/severity' },
			{ name: 'release_date', label: () => m.f_release_date(), kind: 'date' },
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date' },
			{
				name: 'deployed_date',
				label: () => m.f_deployed_date(),
				kind: 'date',
				hint: () => m.hint_deployed_date()
			},
			{ name: 'assets', label: () => m.model_asset_plural(), kind: 'm2m', target: 'assets' },
			{
				name: 'vulnerabilities',
				label: () => m.model_vulnerability_plural(),
				kind: 'm2m',
				target: 'vulnerabilities'
			},
			{
				name: 'filtering_labels',
				label: () => m.f_filtering_labels(),
				kind: 'm2m',
				target: 'filtering-labels'
			}
		],
		filters: [
			domainFilter,
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'patches/status' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'patches/severity' }
		],
		search: true,
		defaultOrdering: 'ref_id'
	},
	'threat-intel': {
		urlModel: 'threat-intel',
		endpoint: 'threat-intel',
		model: 'threatindicator',
		singular: () => m.model_threatindicator(),
		plural: () => m.model_threatindicator_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{
				field: 'indicator_type',
				label: () => m.f_indicator_type(),
				kind: 'choice',
				choices: 'threat-intel/indicator_type'
			},
			{ field: 'value', label: () => m.f_indicator_value() },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'threat-intel/status',
				sort: 'status'
			},
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'threat-intel/severity',
				sort: 'severity'
			},
			{ field: 'last_seen', label: () => m.f_last_seen(), kind: 'day', sort: 'last_seen' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{
				field: 'indicator_type',
				label: () => m.f_indicator_type(),
				kind: 'choice',
				choices: 'threat-intel/indicator_type'
			},
			{ field: 'value', label: () => m.f_indicator_value() },
			{
				field: 'confidence',
				label: () => m.f_confidence(),
				kind: 'choice',
				choices: 'threat-intel/confidence'
			},
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'threat-intel/severity' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'threat-intel/status' },
			{ field: 'source', label: () => m.f_source() },
			{ field: 'first_seen', label: () => m.f_first_seen(), kind: 'day' },
			{ field: 'last_seen', label: () => m.f_last_seen(), kind: 'day' },
			{ field: 'threats', label: () => m.model_threat_plural(), kind: 'm2m' },
			{ field: 'assets', label: () => m.model_asset_plural(), kind: 'm2m' },
			{ field: 'vulnerabilities', label: () => m.model_vulnerability_plural(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			recordFolderField,
			{
				name: 'indicator_type',
				label: () => m.f_indicator_type(),
				kind: 'select',
				choices: 'threat-intel/indicator_type'
			},
			{
				name: 'value',
				label: () => m.f_indicator_value(),
				kind: 'text',
				maxLength: 2048,
				placeholder: '203.0.113.7',
				hint: () => m.hint_indicator_value()
			},
			{
				name: 'confidence',
				label: () => m.f_confidence(),
				kind: 'select',
				choices: 'threat-intel/confidence'
			},
			{ name: 'severity', label: () => m.f_severity(), kind: 'select', choices: 'threat-intel/severity' },
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'threat-intel/status' },
			{ name: 'source', label: () => m.f_source(), kind: 'text', maxLength: 200, placeholder: 'CISA KEV' },
			{ name: 'first_seen', label: () => m.f_first_seen(), kind: 'date' },
			{ name: 'last_seen', label: () => m.f_last_seen(), kind: 'date' },
			{ name: 'threats', label: () => m.model_threat_plural(), kind: 'm2m', target: 'threats' },
			{ name: 'assets', label: () => m.model_asset_plural(), kind: 'm2m', target: 'assets' },
			{
				name: 'vulnerabilities',
				label: () => m.model_vulnerability_plural(),
				kind: 'm2m',
				target: 'vulnerabilities'
			}
		],
		filters: [
			domainFilter,
			{
				field: 'indicator_type',
				label: () => m.f_indicator_type(),
				kind: 'choice',
				choices: 'threat-intel/indicator_type'
			},
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'threat-intel/status' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'threat-intel/severity' }
		],
		search: true,
		defaultOrdering: 'ref_id'
	},
	// R3-2: quick forms, sent by link (also from vendor reviews: the third-party portal).
	questionnaires: {
		urlModel: 'questionnaires',
		endpoint: 'questionnaires',
		model: 'questionnaire',
		singular: () => m.model_questionnaire(),
		plural: () => m.model_questionnaire_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'requests_count', label: () => m.qf_sent_count() },
			{ ...updated, sort: 'updated_at' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'intro', label: () => m.qf_intro() },
			created,
			updated
		],
		fields: [
			{
				name: 'name',
				label: () => m.f_name(),
				kind: 'text',
				required: true,
				maxLength: 200,
				placeholder: 'Supplier security questionnaire'
			},
			{ name: 'folder', label: () => m.f_folder(), kind: 'fk', target: 'folders', required: true },
			{
				name: 'description',
				label: () => m.f_description(),
				kind: 'textarea',
				hint: () => m.qf_description_hint()
			},
			{ name: 'intro', label: () => m.qf_intro(), kind: 'textarea', hint: () => m.qf_intro_hint() }
		],
		filters: [domainFilter],
		search: true,
		defaultOrdering: 'name',
		questionnaire: true
	},
	vendors: {
		urlModel: 'vendors',
		endpoint: 'vendors',
		model: 'vendor',
		singular: () => m.model_vendor(),
		plural: () => m.model_vendor_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'category', label: () => m.f_vendor_category(), kind: 'choice', choices: 'vendors/category' },
			{
				field: 'criticality',
				label: () => m.f_vendor_tier(),
				kind: 'choice',
				choices: 'vendors/criticality',
				sort: 'criticality'
			},
			{ field: 'risk_score', label: () => m.f_vendor_risk_score(), sort: 'risk_score' },
			{
				field: 'next_review_due',
				label: () => m.f_next_review_due(),
				kind: 'day',
				danger: { field: 'review_overdue', label: () => m.overdue_marker() }
			},
			{ field: 'open_findings', label: () => m.f_open_findings() },
			{ field: 'contract_end', label: () => m.f_contract_end(), kind: 'day', sort: 'contract_end' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'category', label: () => m.f_vendor_category(), kind: 'choice', choices: 'vendors/category' },
			{ field: 'service', label: () => m.f_vendor_service() },
			{
				field: 'criticality',
				label: () => m.f_vendor_tier(),
				kind: 'choice',
				choices: 'vendors/criticality'
			},
			{
				field: 'data_classification',
				label: () => m.f_data_classification(),
				kind: 'choice',
				choices: 'vendors/data_classification'
			},
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendors/status' },
			{ field: 'owner', label: () => m.f_internal_owner(), kind: 'm2m' },
			{ field: 'risk_score', label: () => m.f_vendor_risk_score() },
			{
				field: 'review_frequency',
				label: () => m.f_review_frequency(),
				kind: 'choice',
				choices: 'vendors/review_frequency'
			},
			{ field: 'last_review_date', label: () => m.f_last_review_date(), kind: 'day' },
			{
				field: 'next_review_due',
				label: () => m.f_next_review_due(),
				kind: 'day',
				danger: { field: 'review_overdue', label: () => m.overdue_marker() }
			},
			{ field: 'contract_start', label: () => m.f_contract_start(), kind: 'day' },
			{ field: 'contract_end', label: () => m.f_contract_end(), kind: 'day' },
			{ field: 'website', label: () => m.f_website() },
			{ field: 'contact_email', label: () => m.f_contact_email() },
			{ field: 'filtering_labels', label: () => m.f_filtering_labels(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			domainField,
			{ name: 'category', label: () => m.f_vendor_category(), kind: 'select', choices: 'vendors/category' },
			{
				name: 'service',
				label: () => m.f_vendor_service(),
				kind: 'text',
				maxLength: 300,
				placeholder: 'Payroll processing',
				hint: () => m.hint_vendor_service()
			},
			{
				name: 'criticality',
				label: () => m.f_vendor_tier(),
				kind: 'select',
				choices: 'vendors/criticality',
				hint: () => m.hint_vendor_tier()
			},
			{
				name: 'data_classification',
				label: () => m.f_data_classification(),
				kind: 'select',
				choices: 'vendors/data_classification'
			},
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'vendors/status' },
			{ name: 'owner', label: () => m.f_internal_owner(), kind: 'm2m', target: 'users' },
			{
				name: 'risk_score',
				label: () => m.f_vendor_risk_score(),
				kind: 'number',
				nullable: true,
				rule: { min: 0, max: 100 },
				placeholder: '40',
				hint: () => m.hint_vendor_risk_score()
			},
			{
				name: 'review_frequency',
				label: () => m.f_review_frequency(),
				kind: 'select',
				choices: 'vendors/review_frequency'
			},
			{ name: 'contract_start', label: () => m.f_contract_start(), kind: 'date' },
			{ name: 'contract_end', label: () => m.f_contract_end(), kind: 'date' },
			{ name: 'website', label: () => m.f_website(), kind: 'url', placeholder: 'https://' },
			{ name: 'contact_email', label: () => m.f_contact_email(), kind: 'email' },
			{
				name: 'filtering_labels',
				label: () => m.f_filtering_labels(),
				kind: 'm2m',
				target: 'filtering-labels'
			}
		],
		filters: [
			domainFilter,
			{
				field: 'criticality',
				label: () => m.f_vendor_tier(),
				kind: 'choice',
				choices: 'vendors/criticality'
			},
			{ field: 'category', label: () => m.f_vendor_category(), kind: 'choice', choices: 'vendors/category' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendors/status' }
		],
		search: true,
		defaultOrdering: 'name',
		related: [
			{
				id: 'reviews',
				flag: 'third_party',
				title: () => m.model_vendorreview_plural(),
				empty: () => m.vendor_no_reviews(),
				endpoint: 'vendor-reviews',
				param: 'vendor',
				columns: [
					refId,
					nameCol,
					{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendor-reviews/status' },
					{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' },
					{ field: 'completed_date', label: () => m.f_completed_date(), kind: 'day' }
				],
				href: '/vendor-reviews'
			},
			{
				id: 'findings',
				flag: 'third_party',
				title: () => m.model_vendorfinding_plural(),
				empty: () => m.vendor_no_findings(),
				endpoint: 'vendor-findings',
				param: 'vendor',
				columns: [
					refId,
					nameCol,
					{
						field: 'severity',
						label: () => m.f_severity(),
						kind: 'choice',
						choices: 'vendor-findings/severity'
					},
					{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendor-findings/status' },
					{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' }
				],
				href: '/vendor-findings'
			}
		]
	},
	'vendor-reviews': {
		urlModel: 'vendor-reviews',
		endpoint: 'vendor-reviews',
		model: 'vendorreview',
		singular: () => m.model_vendorreview(),
		plural: () => m.model_vendorreview_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'vendor', label: () => asLabel(m.model_vendor()), kind: 'fk' },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'vendor-reviews/status',
				sort: 'status'
			},
			{
				field: 'due_date',
				label: () => m.f_due_date(),
				kind: 'day',
				sort: 'due_date',
				danger: { field: 'overdue', label: () => m.overdue_marker() }
			},
			{ field: 'completed_date', label: () => m.f_completed_date(), kind: 'day', sort: 'completed_date' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'vendor', label: () => asLabel(m.model_vendor()), kind: 'fk' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendor-reviews/status' },
			{
				field: 'due_date',
				label: () => m.f_due_date(),
				kind: 'day',
				danger: { field: 'overdue', label: () => m.overdue_marker() }
			},
			{ field: 'completed_date', label: () => m.f_completed_date(), kind: 'day' },
			{ field: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m' },
			{
				field: 'evidence_refs',
				label: () => m.f_evidence_refs(),
				kind: 'evidenceRefs',
				choices: 'vendor-reviews/evidence_kind'
			},
			{ field: 'evidences', label: () => m.f_evidences(), kind: 'm2m' },
			{ field: 'conclusion', label: () => m.f_conclusion() },
			created,
			updated
		],
		fields: [
			{
				name: 'name',
				label: () => m.f_name(),
				kind: 'text',
				required: true,
				maxLength: 200,
				placeholder: '2026 annual review'
			},
			{
				name: 'vendor',
				label: () => asLabel(m.model_vendor()),
				kind: 'fk',
				target: 'vendors',
				required: true,
				createOnly: true
			},
			{
				name: 'status',
				label: () => m.f_status(),
				kind: 'select',
				choices: 'vendor-reviews/status',
				hint: () => m.hint_review_status()
			},
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date' },
			{
				name: 'completed_date',
				label: () => m.f_completed_date(),
				kind: 'date',
				editOnly: true,
				hint: () => m.hint_completed_date()
			},
			{ name: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m', target: 'users' },
			{
				name: 'evidence_refs',
				label: () => m.f_evidence_refs(),
				kind: 'evidenceRefs',
				choices: 'vendor-reviews/evidence_kind',
				hint: () => m.hint_evidence_refs()
			},
			{ name: 'evidences', label: () => m.f_evidences(), kind: 'm2m', target: 'evidences' },
			{ name: 'conclusion', label: () => m.f_conclusion(), kind: 'textarea' }
		],
		filters: [
			domainFilter,
			{ field: 'vendor', label: () => asLabel(m.model_vendor()), kind: 'fk', target: 'vendors' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendor-reviews/status' }
		],
		search: true,
		defaultOrdering: '-created_at',
		related: [
			{
				id: 'findings',
				flag: 'third_party',
				title: () => m.model_vendorfinding_plural(),
				empty: () => m.vendor_no_findings(),
				endpoint: 'vendor-findings',
				param: 'review',
				columns: [
					refId,
					nameCol,
					{
						field: 'severity',
						label: () => m.f_severity(),
						kind: 'choice',
						choices: 'vendor-findings/severity'
					},
					{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendor-findings/status' }
				],
				href: '/vendor-findings'
			}
		]
	},
	'vendor-findings': {
		urlModel: 'vendor-findings',
		endpoint: 'vendor-findings',
		model: 'vendorfinding',
		singular: () => m.model_vendorfinding(),
		plural: () => m.model_vendorfinding_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'vendor', label: () => asLabel(m.model_vendor()), kind: 'fk' },
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'vendor-findings/severity',
				sort: 'severity'
			},
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'vendor-findings/status',
				sort: 'status'
			},
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{
				field: 'due_date',
				label: () => m.f_due_date(),
				kind: 'day',
				sort: 'due_date',
				danger: { field: 'overdue', label: () => m.overdue_marker() }
			}
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'vendor', label: () => asLabel(m.model_vendor()), kind: 'fk' },
			{ field: 'review', label: () => asLabel(m.model_vendorreview()), kind: 'fk' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'vendor-findings/severity' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendor-findings/status' },
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{
				field: 'due_date',
				label: () => m.f_due_date(),
				kind: 'day',
				danger: { field: 'overdue', label: () => m.overdue_marker() }
			},
			{ field: 'risk_scenarios', label: () => m.f_linked_risks(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{
				name: 'vendor',
				label: () => asLabel(m.model_vendor()),
				kind: 'fk',
				target: 'vendors',
				required: true,
				createOnly: true
			},
			{
				name: 'review',
				label: () => asLabel(m.model_vendorreview()),
				kind: 'fk',
				target: 'vendor-reviews',
				nullable: true,
				hint: () => m.hint_finding_review()
			},
			{ name: 'severity', label: () => m.f_severity(), kind: 'select', choices: 'vendor-findings/severity' },
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'vendor-findings/status' },
			{ name: 'owner', label: () => m.f_owner(), kind: 'm2m', target: 'users' },
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date' },
			{
				name: 'risk_scenarios',
				label: () => m.f_linked_risks(),
				kind: 'm2m',
				target: 'risk-scenarios',
				hint: () => m.hint_linked_risks()
			}
		],
		filters: [
			domainFilter,
			{ field: 'vendor', label: () => asLabel(m.model_vendor()), kind: 'fk', target: 'vendors' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'vendor-findings/severity' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'vendor-findings/status' }
		],
		search: true,
		defaultOrdering: 'ref_id'
	},
	'risk-assessments': {
		urlModel: 'risk-assessments',
		endpoint: 'risk-assessments',
		model: 'riskassessment',
		singular: () => m.model_riskassessment(),
		plural: () => m.model_riskassessment_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
			{ field: 'risk_matrix', label: () => m.f_risk_matrix(), kind: 'fk' },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'risk-assessments/status',
				sort: 'status'
			},
			{ field: 'scenarios_count', label: () => m.f_scenarios_count(), sort: 'scenarios_count' },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day', sort: 'due_date' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'risk-assessments/status' },
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
			{ field: 'risk_matrix', label: () => m.f_risk_matrix(), kind: 'fk' },
			{ field: 'version', label: () => m.f_version() },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' },
			{ field: 'eta', label: () => m.f_eta(), kind: 'day' },
			{ field: 'authors', label: () => m.f_authors(), kind: 'm2m' },
			{ field: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m' },
			{ field: 'is_locked', label: () => m.f_is_locked(), kind: 'bool' },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'observation', label: () => m.f_observation() }
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{
				name: 'version',
				label: () => m.f_version(),
				kind: 'text',
				maxLength: 100,
				hint: () => m.hint_version()
			},
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ name: 'perimeter', label: () => m.f_perimeter(), kind: 'fk', target: 'perimeters', required: true },
			{
				name: 'risk_matrix',
				label: () => m.f_risk_matrix(),
				kind: 'fk',
				target: 'risk-matrices',
				required: true,
				createOnly: true,
				hint: () => m.hint_matrix_fixed()
			},
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'risk-assessments/status' },
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date' },
			{ name: 'eta', label: () => m.f_eta(), kind: 'date' },
			{ name: 'authors', label: () => m.f_authors(), kind: 'm2m', target: 'users' },
			{ name: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m', target: 'users' },
			{ name: 'observation', label: () => m.f_observation(), kind: 'textarea', editOnly: true }
		],
		filters: [
			domainFilter,
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk', target: 'perimeters' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'risk-assessments/status' }
		],
		search: true,
		defaultOrdering: '-created_at'
	},
	// R3-3 business impact analysis: the analysis page rates each asset over time.
	'business-impact-analyses': {
		urlModel: 'business-impact-analyses',
		endpoint: 'business-impact-analyses',
		model: 'businessimpactanalysis',
		singular: () => m.model_businessimpactanalysis(),
		plural: () => m.model_businessimpactanalysis_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'business-impact-analyses/status',
				sort: 'status'
			},
			{ field: 'assets_count', label: () => m.bia_assets_count(), sort: 'assets_count' },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day', sort: 'due_date' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'business-impact-analyses/status'
			},
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
			{ field: 'risk_matrix', label: () => m.bia_impact_scale(), kind: 'fk' },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' },
			{ field: 'authors', label: () => m.f_authors(), kind: 'm2m' },
			{ field: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m' },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'observation', label: () => m.f_observation() }
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{
				name: 'perimeter',
				label: () => m.f_perimeter(),
				kind: 'fk',
				target: 'perimeters',
				required: true,
				createOnly: true
			},
			{
				name: 'risk_matrix',
				label: () => m.bia_impact_scale(),
				kind: 'fk',
				target: 'risk-matrices',
				required: true,
				createOnly: true,
				hint: () => m.bia_matrix_hint()
			},
			{
				name: 'status',
				label: () => m.f_status(),
				kind: 'select',
				choices: 'business-impact-analyses/status'
			},
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date' },
			{ name: 'authors', label: () => m.f_authors(), kind: 'm2m', target: 'users' },
			{ name: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m', target: 'users' },
			{ name: 'observation', label: () => m.f_observation(), kind: 'textarea', editOnly: true }
		],
		filters: [
			domainFilter,
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk', target: 'perimeters' },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'business-impact-analyses/status'
			}
		],
		search: true,
		defaultOrdering: '-created_at'
	},
	'asset-assessments': {
		urlModel: 'asset-assessments',
		endpoint: 'asset-assessments',
		model: 'assetassessment',
		singular: () => m.model_assetassessment(),
		plural: () => m.model_assetassessment_plural(),
		nameField: 'asset',
		columns: [
			{ field: 'asset', label: () => asLabel(m.model_asset()), kind: 'fk' },
			{ field: 'bia', label: () => asLabel(m.model_businessimpactanalysis()), kind: 'fk' },
			{ field: 'dependencies', label: () => m.bia_dependencies(), kind: 'm2m' }
		],
		detail: [
			{ field: 'asset', label: () => asLabel(m.model_asset()), kind: 'fk' },
			{ field: 'bia', label: () => asLabel(m.model_businessimpactanalysis()), kind: 'fk' },
			{ field: 'dependencies', label: () => m.bia_dependencies(), kind: 'm2m' },
			{ field: 'observation', label: () => m.f_observation() },
			created,
			updated
		],
		fields: [
			{
				name: 'bia',
				label: () => asLabel(m.model_businessimpactanalysis()),
				kind: 'fk',
				target: 'business-impact-analyses',
				required: true,
				createOnly: true
			},
			{
				name: 'asset',
				label: () => asLabel(m.model_asset()),
				kind: 'fk',
				target: 'assets',
				required: true,
				createOnly: true,
				optionsQuery: 'type=PR',
				hint: () => m.bia_asset_hint()
			},
			{
				name: 'dependencies',
				label: () => m.bia_dependencies(),
				kind: 'm2m',
				target: 'assets',
				optionsQuery: 'type=SP',
				hint: () => m.bia_dependencies_hint()
			},
			{ name: 'observation', label: () => m.f_observation(), kind: 'textarea' }
		],
		filters: [],
		search: true,
		openAt: (row) => `/business-impact-analyses/${(row.bia as { id: string }).id}`
	},
	// R3-3 EBIOS RM: the study page holds the five workshops; each part also has its own page.
	'ebios-studies': {
		urlModel: 'ebios-studies',
		endpoint: 'ebios-studies',
		model: 'ebiosstudy',
		singular: () => m.model_ebiosstudy(),
		plural: () => m.model_ebiosstudy_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'ebios-studies/status',
				sort: 'status'
			},
			{ field: 'risk_assessment', label: () => asLabel(m.model_riskassessment()), kind: 'fk' },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day', sort: 'due_date' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'ebios-studies/status' },
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
			{ field: 'risk_matrix', label: () => m.f_risk_matrix(), kind: 'fk' },
			{ field: 'version', label: () => m.f_version() },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' },
			{ field: 'authors', label: () => m.f_authors(), kind: 'm2m' },
			{ field: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m' },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'observation', label: () => m.f_observation() }
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{
				name: 'version',
				label: () => m.f_version(),
				kind: 'text',
				maxLength: 100,
				hint: () => m.hint_version()
			},
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{
				name: 'perimeter',
				label: () => m.f_perimeter(),
				kind: 'fk',
				target: 'perimeters',
				required: true,
				createOnly: true
			},
			{
				name: 'risk_matrix',
				label: () => m.f_risk_matrix(),
				kind: 'fk',
				target: 'risk-matrices',
				required: true,
				createOnly: true,
				hint: () => m.eb_matrix_hint()
			},
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'ebios-studies/status' },
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date' },
			{ name: 'authors', label: () => m.f_authors(), kind: 'm2m', target: 'users' },
			{ name: 'reviewers', label: () => m.f_reviewers(), kind: 'm2m', target: 'users' },
			{
				name: 'assets',
				label: () => m.eb_assets(),
				kind: 'm2m',
				target: 'assets',
				editOnly: true,
				hint: () => m.eb_assets_hint()
			},
			{
				name: 'compliance_assessments',
				label: () => m.eb_baseline(),
				kind: 'm2m',
				target: 'compliance-assessments',
				editOnly: true,
				hint: () => m.eb_baseline_hint()
			},
			{ name: 'baseline_notes', label: () => m.eb_baseline_notes(), kind: 'textarea', editOnly: true },
			{ name: 'observation', label: () => m.f_observation(), kind: 'textarea', editOnly: true }
		],
		filters: [
			domainFilter,
			{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk', target: 'perimeters' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'ebios-studies/status' }
		],
		search: true,
		defaultOrdering: '-created_at'
	},
	'feared-events': studyPart({
		urlModel: 'feared-events',
		model: 'fearedevent',
		singular: () => m.model_fearedevent(),
		plural: () => m.model_fearedevent_plural(),
		columns: [
			{ field: 'assets', label: () => m.eb_business_values(), kind: 'm2m' },
			{
				field: 'qualifications',
				label: () => m.rs_qualifications(),
				kind: 'option',
				choices: 'risk-scenarios/qualifications'
			}
		],
		fields: [
			{
				name: 'assets',
				label: () => m.eb_business_values(),
				kind: 'm2m',
				target: 'assets',
				optionsQuery: 'type=PR'
			},
			{
				name: 'qualifications',
				label: () => m.rs_qualifications(),
				kind: 'multiselect',
				choices: 'risk-scenarios/qualifications'
			}
		]
	}),
	'ro-to': studyPart({
		urlModel: 'ro-to',
		model: 'roto',
		singular: () => m.model_roto(),
		plural: () => m.model_roto_plural(),
		nameLabel: () => m.eb_target_objective(),
		columns: [
			{ field: 'risk_origin', label: () => m.eb_risk_origin(), kind: 'choice', choices: 'ro-to/risk_origin' },
			{ field: 'motivation', label: () => m.eb_motivation(), kind: 'choice', choices: 'ro-to/motivation' },
			{ field: 'resources', label: () => m.eb_resources(), kind: 'choice', choices: 'ro-to/motivation' },
			{ field: 'activity', label: () => m.eb_activity(), kind: 'choice', choices: 'ro-to/motivation' },
			{ field: 'pertinence', label: () => m.eb_pertinence(), kind: 'choice', choices: 'ro-to/motivation' },
			{ field: 'feared_events', label: () => m.model_fearedevent_plural(), kind: 'm2m' }
		],
		fields: [
			{
				name: 'risk_origin',
				label: () => m.eb_risk_origin(),
				kind: 'select',
				choices: 'ro-to/risk_origin',
				required: true
			},
			{ name: 'motivation', label: () => m.eb_motivation(), kind: 'select', choices: 'ro-to/motivation' },
			{ name: 'resources', label: () => m.eb_resources(), kind: 'select', choices: 'ro-to/motivation' },
			{
				name: 'activity',
				label: () => m.eb_activity(),
				kind: 'select',
				choices: 'ro-to/motivation',
				hint: () => m.eb_activity_hint()
			},
			{
				name: 'feared_events',
				label: () => m.model_fearedevent_plural(),
				kind: 'm2m',
				target: 'feared-events'
			}
		]
	}),
	stakeholders: studyPart({
		urlModel: 'stakeholders',
		model: 'stakeholder',
		singular: () => m.model_stakeholder(),
		plural: () => m.model_stakeholder_plural(),
		columns: [
			{ field: 'category', label: () => m.f_category(), kind: 'choice', choices: 'stakeholders/category' },
			{ field: 'vendor', label: () => asLabel(m.model_vendor()), kind: 'fk' },
			{ field: 'dependency', label: () => m.eb_dependency(), kind: 'choice', choices: 'ro-to/motivation' },
			{ field: 'penetration', label: () => m.eb_penetration(), kind: 'choice', choices: 'ro-to/motivation' },
			{ field: 'maturity', label: () => m.eb_maturity(), kind: 'choice', choices: 'ro-to/motivation' },
			{ field: 'trust', label: () => m.eb_trust(), kind: 'choice', choices: 'ro-to/motivation' },
			{ field: 'threat_level', label: () => m.eb_threat_level() },
			{ field: 'applied_controls', label: () => m.model_appliedcontrol_plural(), kind: 'm2m' }
		],
		fields: [
			{ name: 'category', label: () => m.f_category(), kind: 'select', choices: 'stakeholders/category' },
			{
				name: 'vendor',
				label: () => asLabel(m.model_vendor()),
				kind: 'fk',
				target: 'vendors',
				nullable: true,
				hint: () => m.eb_vendor_hint()
			},
			{ name: 'dependency', label: () => m.eb_dependency(), kind: 'select', choices: 'ro-to/motivation' },
			{ name: 'penetration', label: () => m.eb_penetration(), kind: 'select', choices: 'ro-to/motivation' },
			{ name: 'maturity', label: () => m.eb_maturity(), kind: 'select', choices: 'ro-to/motivation' },
			{
				name: 'trust',
				label: () => m.eb_trust(),
				kind: 'select',
				choices: 'ro-to/motivation',
				hint: () => m.eb_threat_level_hint()
			},
			{
				name: 'applied_controls',
				label: () => m.model_appliedcontrol_plural(),
				kind: 'm2m',
				target: 'applied-controls'
			}
		]
	}),
	'strategic-scenarios': studyPart({
		urlModel: 'strategic-scenarios',
		model: 'strategicscenario',
		singular: () => m.model_strategicscenario(),
		plural: () => m.model_strategicscenario_plural(),
		columns: [
			{ field: 'ro_to', label: () => asLabel(m.model_roto()), kind: 'fk' },
			{ field: 'feared_events', label: () => m.model_fearedevent_plural(), kind: 'm2m' },
			{ field: 'stakeholders', label: () => m.model_stakeholder_plural(), kind: 'm2m' }
		],
		fields: [
			{ name: 'ro_to', label: () => asLabel(m.model_roto()), kind: 'fk', target: 'ro-to', required: true },
			{
				name: 'feared_events',
				label: () => m.model_fearedevent_plural(),
				kind: 'm2m',
				target: 'feared-events',
				hint: () => m.eb_strategic_gravity_hint()
			},
			{ name: 'stakeholders', label: () => m.model_stakeholder_plural(), kind: 'm2m', target: 'stakeholders' }
		]
	}),
	'operational-scenarios': studyPart({
		urlModel: 'operational-scenarios',
		model: 'operationalscenario',
		singular: () => m.model_operationalscenario(),
		plural: () => m.model_operationalscenario_plural(),
		columns: [
			{ field: 'strategic_scenario', label: () => asLabel(m.model_strategicscenario()), kind: 'fk' },
			{ field: 'assets', label: () => m.eb_supporting_assets(), kind: 'm2m' },
			{ field: 'threats', label: () => m.model_threat_plural(), kind: 'm2m' },
			{ field: 'applied_controls', label: () => m.model_appliedcontrol_plural(), kind: 'm2m' },
			{ field: 'risk_scenario', label: () => asLabel(m.model_riskscenario()), kind: 'fk' }
		],
		fields: [
			{
				name: 'strategic_scenario',
				label: () => asLabel(m.model_strategicscenario()),
				kind: 'fk',
				target: 'strategic-scenarios',
				required: true
			},
			{
				name: 'assets',
				label: () => m.eb_supporting_assets(),
				kind: 'm2m',
				target: 'assets',
				optionsQuery: 'type=SP'
			},
			{ name: 'threats', label: () => m.model_threat_plural(), kind: 'm2m', target: 'threats' },
			{
				name: 'applied_controls',
				label: () => m.model_appliedcontrol_plural(),
				kind: 'm2m',
				target: 'applied-controls'
			}
		]
	}),
	'risk-scenarios': {
		urlModel: 'risk-scenarios',
		endpoint: 'risk-scenarios',
		model: 'riskscenario',
		singular: () => m.model_riskscenario(),
		plural: () => m.model_riskscenario_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'risk_assessment', label: () => m.f_risk_assessment(), kind: 'fk' },
			{ field: 'assets', label: () => m.model_asset_plural(), kind: 'm2m' },
			{ field: 'risk_levels.current', label: () => m.f_current_level(), kind: 'risk', sort: 'current_level' },
			{
				field: 'risk_levels.residual',
				label: () => m.f_residual_level(),
				kind: 'risk',
				sort: 'residual_level'
			},
			{
				field: 'treatment',
				label: () => m.f_treatment(),
				kind: 'choice',
				choices: 'risk-scenarios/treatment',
				sort: 'treatment'
			},
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' }
		],
		detail: [],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{
				name: 'risk_assessment',
				label: () => m.f_risk_assessment(),
				kind: 'fk',
				target: 'risk-assessments',
				required: true,
				createOnly: true
			}
		],
		filters: [
			domainFilter,
			{
				field: 'risk_assessment',
				label: () => m.f_risk_assessment(),
				kind: 'fk',
				target: 'risk-assessments'
			},
			{
				field: 'treatment',
				label: () => m.f_treatment(),
				kind: 'choice',
				choices: 'risk-scenarios/treatment'
			},
			{ field: 'high', label: () => m.f_high_risk(), kind: 'bool' },
			{ field: 'cell', label: () => m.f_heat_cell(), kind: 'text', hidden: true, shownAs: 'cell_name' }
		],
		search: true,
		defaultOrdering: 'created_at'
	},
	'risk-acceptances': {
		urlModel: 'risk-acceptances',
		endpoint: 'risk-acceptances',
		model: 'riskacceptance',
		singular: () => m.model_riskacceptance(),
		plural: () => m.model_riskacceptance_plural(),
		nameField: 'name',
		columns: [
			nameCol,
			{
				field: 'state',
				label: () => m.f_state(),
				kind: 'choice',
				choices: 'risk-acceptances/state',
				sort: 'state',
				danger: { field: 'expired', label: () => m.expired_marker() }
			},
			{ field: 'approver', label: () => m.f_approver(), kind: 'fk' },
			{ field: 'risk_scenarios', label: () => m.model_riskscenario_plural(), kind: 'm2m' },
			{ field: 'expiry_date', label: () => m.f_expiry_date(), kind: 'day', sort: 'expiry_date' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' }
		],
		detail: [
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{
				field: 'state',
				label: () => m.f_state(),
				kind: 'choice',
				choices: 'risk-acceptances/state',
				danger: { field: 'expired', label: () => m.expired_marker() }
			},
			{ field: 'risk_scenarios', label: () => m.model_riskscenario_plural(), kind: 'm2m' },
			{ field: 'requested_by', label: () => m.f_requested_by(), kind: 'fk' },
			{ field: 'approver', label: () => m.f_approver(), kind: 'fk' },
			{ field: 'expiry_date', label: () => m.f_expiry_date(), kind: 'day' },
			{ field: 'justification', label: () => m.f_justification() },
			{ field: 'submitted_at', label: () => m.f_submitted_at(), kind: 'date' },
			{ field: 'accepted_at', label: () => m.f_accepted_at(), kind: 'date' },
			{ field: 'rejected_at', label: () => m.f_rejected_at(), kind: 'date' },
			{ field: 'revoked_at', label: () => m.f_revoked_at(), kind: 'date' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ ...domainField, createOnly: true },
			{
				name: 'risk_scenarios',
				label: () => m.model_riskscenario_plural(),
				kind: 'm2m',
				target: 'risk-scenarios',
				required: true,
				hint: () => m.hint_acceptance_scenarios()
			},
			{
				name: 'approver',
				label: () => m.f_approver(),
				kind: 'fk',
				target: 'users',
				nullable: true,
				hint: () => m.hint_approver()
			},
			{
				name: 'expiry_date',
				label: () => m.f_expiry_date(),
				kind: 'date',
				hint: () => m.hint_acceptance_expiry()
			}
		],
		filters: [
			domainFilter,
			{ field: 'state', label: () => m.f_state(), kind: 'choice', choices: 'risk-acceptances/state' },
			{ field: 'approver', label: () => m.f_approver(), kind: 'fk', target: 'users' },
			{ field: 'expired', label: () => m.f_expired(), kind: 'bool' }
		],
		search: true,
		defaultOrdering: '-created_at',
		workflow: {
			submit: { label: () => m.wf_submit(), primary: true },
			accept: { label: () => m.wf_accept(), primary: true, note: () => m.wf_accept_note() },
			reject: { label: () => m.wf_reject(), note: () => m.wf_reject_note() },
			revoke: { label: () => m.wf_revoke(), confirm: () => m.wf_revoke_confirm() }
		}
	},
	'security-exceptions': {
		urlModel: 'security-exceptions',
		endpoint: 'security-exceptions',
		model: 'securityexception',
		singular: () => m.model_securityexception(),
		plural: () => m.model_securityexception_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'security-exceptions/severity',
				sort: 'severity'
			},
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'security-exceptions/status',
				sort: 'status'
			},
			{ field: 'approver', label: () => m.f_approver(), kind: 'fk' },
			{ field: 'expiration_date', label: () => m.f_expiry_date(), kind: 'day', sort: 'expiration_date' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'security-exceptions/severity'
			},
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'security-exceptions/status' },
			{ field: 'owners', label: () => m.f_owners(), kind: 'm2m' },
			{ field: 'approver', label: () => m.f_approver(), kind: 'fk' },
			{ field: 'expiration_date', label: () => m.f_expiry_date(), kind: 'day' },
			{ field: 'approved_at', label: () => m.f_approved_at(), kind: 'date' },
			{ field: 'requirement_assessments', label: () => m.f_requirements(), kind: 'm2m' },
			{ field: 'applied_controls', label: () => m.model_appliedcontrol_plural(), kind: 'm2m' },
			{ field: 'assets', label: () => m.model_asset_plural(), kind: 'm2m' },
			{ field: 'risk_scenarios', label: () => m.model_riskscenario_plural(), kind: 'm2m' },
			{ field: 'vulnerabilities', label: () => m.model_vulnerability_plural(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ ...domainField, createOnly: true },
			{
				name: 'severity',
				label: () => m.f_severity(),
				kind: 'select',
				choices: 'security-exceptions/severity'
			},
			{
				name: 'status',
				label: () => m.f_status(),
				kind: 'select',
				choices: 'security-exceptions/status',
				hint: () => m.hint_exception_status()
			},
			{ name: 'owners', label: () => m.f_owners(), kind: 'm2m', target: 'users' },
			{
				name: 'approver',
				label: () => m.f_approver(),
				kind: 'fk',
				target: 'users',
				nullable: true,
				hint: () => m.hint_approver()
			},
			{
				name: 'expiration_date',
				label: () => m.f_expiry_date(),
				kind: 'date',
				hint: () => m.hint_exception_expiry()
			},
			{
				name: 'applied_controls',
				label: () => m.model_appliedcontrol_plural(),
				kind: 'm2m',
				target: 'applied-controls'
			},
			{ name: 'assets', label: () => m.model_asset_plural(), kind: 'm2m', target: 'assets' },
			{
				name: 'risk_scenarios',
				label: () => m.model_riskscenario_plural(),
				kind: 'm2m',
				target: 'risk-scenarios'
			},
			{
				name: 'vulnerabilities',
				label: () => m.model_vulnerability_plural(),
				kind: 'm2m',
				target: 'vulnerabilities'
			}
		],
		filters: [
			domainFilter,
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'security-exceptions/status' },
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'security-exceptions/severity'
			},
			{ field: 'approver', label: () => m.f_approver(), kind: 'fk', target: 'users' }
		],
		search: true,
		defaultOrdering: 'ref_id',
		workflow: { approve: { label: () => m.wf_approve(), primary: true } }
	},
	incidents: {
		urlModel: 'incidents',
		endpoint: 'incidents',
		tickets: 'incident',
		model: 'incident',
		singular: () => m.model_incident(),
		plural: () => m.model_incident_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'incidents/severity',
				sort: 'severity'
			},
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'incidents/status',
				sort: 'status'
			},
			{ field: 'owners', label: () => m.f_owners(), kind: 'm2m' },
			{ field: 'reported_at', label: () => m.f_reported_at(), kind: 'date', sort: 'reported_at' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'incidents/severity' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'incidents/status' },
			{ field: 'detection', label: () => m.f_detection(), kind: 'choice', choices: 'incidents/detection' },
			{
				field: 'qualifications',
				label: () => m.rs_qualifications(),
				kind: 'option',
				choices: 'risk-scenarios/qualifications'
			},
			{ field: 'reported_at', label: () => m.f_reported_at(), kind: 'date' },
			{ field: 'owners', label: () => m.f_owners(), kind: 'm2m' },
			{ field: 'assets', label: () => m.model_asset_plural(), kind: 'm2m' },
			{ field: 'threats', label: () => m.model_threat_plural(), kind: 'm2m' },
			{ field: 'risk_scenarios', label: () => m.model_riskscenario_plural(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ ...domainField, createOnly: true },
			{ name: 'severity', label: () => m.f_severity(), kind: 'select', choices: 'incidents/severity' },
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'incidents/status' },
			{ name: 'detection', label: () => m.f_detection(), kind: 'select', choices: 'incidents/detection' },
			{
				name: 'qualifications',
				label: () => m.rs_qualifications(),
				kind: 'multiselect',
				choices: 'risk-scenarios/qualifications'
			},
			{ name: 'owners', label: () => m.f_owners(), kind: 'm2m', target: 'users' },
			{ name: 'assets', label: () => m.model_asset_plural(), kind: 'm2m', target: 'assets' },
			{ name: 'threats', label: () => m.model_threat_plural(), kind: 'm2m', target: 'threats' },
			{
				name: 'risk_scenarios',
				label: () => m.model_riskscenario_plural(),
				kind: 'm2m',
				target: 'risk-scenarios'
			}
		],
		filters: [
			domainFilter,
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'incidents/status' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'incidents/severity' },
			{ field: 'detection', label: () => m.f_detection(), kind: 'choice', choices: 'incidents/detection' }
		],
		search: true,
		defaultOrdering: '-reported_at',
		timeline: true
	},
	'findings-assessments': {
		urlModel: 'findings-assessments',
		endpoint: 'findings-assessments',
		model: 'findingsassessment',
		singular: () => m.model_findingsassessment(),
		plural: () => m.model_findingsassessment_plural(),
		nameField: 'name',
		columns: [
			nameCol,
			{
				field: 'category',
				label: () => m.f_category(),
				kind: 'choice',
				choices: 'findings-assessments/category'
			},
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'findings-assessments/status',
				sort: 'status'
			},
			{ field: 'performed_by', label: () => m.f_performed_by() },
			{ field: 'open_findings', label: () => m.f_open_findings() },
			{ field: 'report_date', label: () => m.f_report_date(), kind: 'day', sort: 'report_date' }
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{
				field: 'category',
				label: () => m.f_category(),
				kind: 'choice',
				choices: 'findings-assessments/category'
			},
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'findings-assessments/status' },
			{ field: 'performed_by', label: () => m.f_performed_by() },
			{ field: 'report_date', label: () => m.f_report_date(), kind: 'day' },
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{ field: 'findings_count', label: () => m.f_findings_count() },
			{ field: 'open_findings', label: () => m.f_open_findings() },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ ...domainField, createOnly: true },
			{
				name: 'category',
				label: () => m.f_category(),
				kind: 'select',
				choices: 'findings-assessments/category'
			},
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'findings-assessments/status' },
			{
				name: 'performed_by',
				label: () => m.f_performed_by(),
				kind: 'text',
				maxLength: 200,
				hint: () => m.hint_performed_by()
			},
			{ name: 'report_date', label: () => m.f_report_date(), kind: 'date' },
			{ name: 'owner', label: () => m.f_owner(), kind: 'm2m', target: 'users' }
		],
		filters: [
			domainFilter,
			{
				field: 'category',
				label: () => m.f_category(),
				kind: 'choice',
				choices: 'findings-assessments/category'
			},
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'findings-assessments/status' }
		],
		search: true,
		defaultOrdering: '-created_at',
		related: [
			{
				id: 'findings',
				title: () => m.model_finding_plural(),
				empty: () => m.findings_empty(),
				endpoint: 'findings',
				param: 'findings_assessment',
				columns: [
					refId,
					nameCol,
					{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'findings/severity' },
					{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'findings/status' },
					{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' }
				],
				href: '/findings'
			}
		]
	},
	findings: {
		urlModel: 'findings',
		endpoint: 'findings',
		tickets: 'finding',
		model: 'finding',
		singular: () => m.model_finding(),
		plural: () => m.model_finding_plural(),
		nameField: 'name',
		columns: [
			refId,
			nameCol,
			{ field: 'findings_assessment', label: () => asLabel(m.model_findingsassessment()), kind: 'fk' },
			{
				field: 'severity',
				label: () => m.f_severity(),
				kind: 'choice',
				choices: 'findings/severity',
				sort: 'severity'
			},
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'findings/status',
				sort: 'status'
			},
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{
				field: 'due_date',
				label: () => m.f_due_date(),
				kind: 'day',
				sort: 'due_date',
				danger: { field: 'overdue', label: () => m.overdue_marker() }
			}
		],
		detail: [
			{ field: 'ref_id', label: () => m.f_ref_id() },
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'findings_assessment', label: () => asLabel(m.model_findingsassessment()), kind: 'fk' },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'findings/severity' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'findings/status' },
			{ field: 'owner', label: () => m.f_owner(), kind: 'm2m' },
			{ field: 'eta', label: () => m.f_eta(), kind: 'day' },
			{
				field: 'due_date',
				label: () => m.f_due_date(),
				kind: 'day',
				danger: { field: 'overdue', label: () => m.overdue_marker() }
			},
			{ field: 'applied_controls', label: () => m.model_appliedcontrol_plural(), kind: 'm2m' },
			{ field: 'vulnerabilities', label: () => m.model_vulnerability_plural(), kind: 'm2m' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'ref_id', label: () => m.f_ref_id(), kind: 'text', maxLength: 100 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{
				name: 'findings_assessment',
				label: () => asLabel(m.model_findingsassessment()),
				kind: 'fk',
				target: 'findings-assessments',
				required: true,
				createOnly: true
			},
			{ name: 'severity', label: () => m.f_severity(), kind: 'select', choices: 'findings/severity' },
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'findings/status' },
			{ name: 'owner', label: () => m.f_owner(), kind: 'm2m', target: 'users' },
			{ name: 'eta', label: () => m.f_eta(), kind: 'date' },
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date' },
			{
				name: 'applied_controls',
				label: () => m.model_appliedcontrol_plural(),
				kind: 'm2m',
				target: 'applied-controls'
			},
			{
				name: 'vulnerabilities',
				label: () => m.model_vulnerability_plural(),
				kind: 'm2m',
				target: 'vulnerabilities'
			}
		],
		filters: [
			domainFilter,
			{
				field: 'findings_assessment',
				label: () => asLabel(m.model_findingsassessment()),
				kind: 'fk',
				target: 'findings-assessments'
			},
			{ field: 'severity', label: () => m.f_severity(), kind: 'choice', choices: 'findings/severity' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'findings/status' },
			{ field: 'open', label: () => m.f_open_only(), kind: 'bool' }
		],
		search: true,
		defaultOrdering: 'ref_id'
	},
	campaigns: {
		urlModel: 'campaigns',
		endpoint: 'campaigns',
		model: 'campaign',
		singular: () => m.model_campaign(),
		plural: () => m.model_campaign_plural(),
		nameField: 'name',
		columns: [
			nameCol,
			{ field: 'framework', label: () => m.f_framework(), kind: 'fk' },
			{
				field: 'status',
				label: () => m.f_status(),
				kind: 'choice',
				choices: 'campaigns/status',
				sort: 'status'
			},
			{ field: 'audits_count', label: () => m.f_audits_count() },
			{ field: 'progress', label: () => m.f_progress(), kind: 'percent' },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day', sort: 'due_date' }
		],
		detail: [
			{ field: 'name', label: () => m.f_name() },
			{ field: 'description', label: () => m.f_description() },
			{ field: 'folder', label: () => m.f_folder(), kind: 'fk' },
			{ field: 'framework', label: () => m.f_framework(), kind: 'fk' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'campaigns/status' },
			{ field: 'perimeters', label: () => m.f_perimeters(), kind: 'm2m' },
			{ field: 'eta', label: () => m.f_eta(), kind: 'day' },
			{ field: 'due_date', label: () => m.f_due_date(), kind: 'day' },
			{ field: 'audits_count', label: () => m.f_audits_count() },
			{ field: 'progress', label: () => m.f_progress(), kind: 'percent' },
			{ field: 'compliance_percentage', label: () => m.f_compliance(), kind: 'percent' },
			created,
			updated
		],
		fields: [
			{ name: 'name', label: () => m.f_name(), kind: 'text', required: true, maxLength: 200 },
			{ name: 'description', label: () => m.f_description(), kind: 'textarea' },
			{ ...domainField, createOnly: true },
			{
				name: 'framework',
				label: () => m.f_framework(),
				kind: 'fk',
				target: 'frameworks',
				required: true,
				createOnly: true
			},
			{
				name: 'perimeters',
				label: () => m.f_perimeters(),
				kind: 'm2m',
				target: 'perimeters',
				required: true,
				hint: () => m.hint_campaign_perimeters()
			},
			{ name: 'status', label: () => m.f_status(), kind: 'select', choices: 'campaigns/status' },
			{ name: 'eta', label: () => m.f_eta(), kind: 'date' },
			{ name: 'due_date', label: () => m.f_due_date(), kind: 'date', hint: () => m.hint_campaign_dates() }
		],
		filters: [
			domainFilter,
			{ field: 'framework', label: () => m.f_framework(), kind: 'fk', target: 'frameworks' },
			{ field: 'status', label: () => m.f_status(), kind: 'choice', choices: 'campaigns/status' }
		],
		search: true,
		defaultOrdering: '-created_at',
		related: [
			{
				id: 'audits',
				title: () => m.model_complianceassessment_plural(),
				empty: () => m.campaign_audits_empty(),
				endpoint: 'compliance-assessments',
				param: 'campaign',
				columns: [
					nameCol,
					{ field: 'perimeter', label: () => m.f_perimeter(), kind: 'fk' },
					{
						field: 'status',
						label: () => m.f_status(),
						kind: 'choice',
						choices: 'compliance-assessments/status'
					},
					{ field: 'progress', label: () => m.f_progress(), kind: 'percent' },
					{ field: 'compliance_percentage', label: () => m.f_compliance(), kind: 'percent' }
				],
				href: '/compliance-assessments'
			}
		]
	}
};

export function isUrlModel(value: string): value is UrlModel {
	return Object.hasOwn(REGISTRY, value);
}

export function getModel(urlModel: string): ModelDef | null {
	return isUrlModel(urlModel) ? REGISTRY[urlModel] : null;
}

/** LG-23: does the user hold `<verb>_<model>` on any folder? */
export function holdsAnywhere(permissions: Record<string, string[]> | undefined, codename: string): boolean {
	return (permissions?.[codename]?.length ?? 0) > 0;
}

/** Fields a form shows: create hides editOnly, edit hides createOnly. */
export function formFields(def: ModelDef, mode: 'create' | 'edit'): FieldDef[] {
	return def.fields.filter((f) => (mode === 'create' ? !f.editOnly : !f.createOnly));
}

/** How an object is named in a list of options or a heading (the API's `__str__`). */
export function labelOf(def: ModelDef, obj: Record<string, unknown>): string {
	if (def.urlModel === 'users') {
		const full = `${String(obj.first_name ?? '')} ${String(obj.last_name ?? '')}`.trim();
		return full ? `${full} <${String(obj.email)}>` : String(obj.email ?? '');
	}
	if (def.refName && obj.ref_id) return `${String(obj.ref_id)} - ${String(obj.name ?? '')}`;
	const value = obj[def.nameField];
	if (value && typeof value === 'object' && 'str' in value) return String((value as { str: unknown }).str);
	return String(value ?? obj.id ?? '');
}

/**
 * A list row's rights from current-user.permissions (LG-23), mirroring the API: the row's IAM folder
 * is the folder itself for domains, else its `folder`. Rows without one (users, roles, labels) live on
 * the root, which holding the permission anywhere covers (ADR-0008 rule 1). Builtin rows are read-only.
 */
export function rowCan(
	def: ModelDef,
	row: Record<string, unknown>,
	verb: 'change' | 'delete',
	permissions: Record<string, string[]> | undefined
): boolean {
	if (def.openAt) return false;
	if (def.builtinReadOnly && row.builtin) return false;
	if (def.libraryReadOnly && row.library) return false;
	const ids = permissions?.[`${verb}_${def.model}`];
	if (!ids?.length) return false;
	const folder = def.urlModel === 'folders' ? row.id : (row.folder as { id?: string } | undefined)?.id;
	return typeof folder === 'string' ? ids.includes(folder) : true;
}

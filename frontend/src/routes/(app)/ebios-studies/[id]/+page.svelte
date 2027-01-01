<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { inSentence } from '#lib/utils/case.ts';
	import DetailView from '#lib/components/DetailView.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import ModelForm from '#lib/components/ModelForm.svelte';
	import RiskLevelChip from '#lib/components/RiskLevelChip.svelte';
	import { drawers, toggleDrawer } from '#lib/utils/drawers.svelte.ts';
	import { getModel, type ModelDef } from '#lib/utils/crud.ts';
	import { PARTS, type PartKey } from '#lib/utils/ebios.ts';
	import { formatValue } from '#lib/utils/format.ts';
	import type { RiskLevel } from '#lib/utils/risk.ts';
	import type { ApiObject, Ref } from '#lib/types.ts';

	/**
	 * R3-3 EBIOS RM study: the five workshops in order. Each part is added here and opens on its own
	 * page; severities and likelihoods are rated here, on the study matrix's scales.
	 */
	let { data, form } = $props();

	type Scale = { id: number; name: string }[];
	type Part = (typeof PARTS)[number];
	type CreateForm = (typeof data.createForms)[PartKey];

	/** The registry's columns, less the reference and name shown first. */
	const shownColumns = (def: ModelDef) => def.columns.filter((c) => !['ref_id', 'name'].includes(c.field));

	const scales = $derived(data.obj.scales as { impact: Scale; probability: Scale });
	const rights = $derived((data.obj.permissions ?? {}) as Record<string, boolean>);
	const actionError = $derived(form && 'actionError' in form ? String(form.actionError) : null);
	const linked = $derived(data.obj.risk_assessment as Ref | null);
	const studyQuery = $derived(`study=${data.obj.id}`);
	const part = (key: PartKey) => PARTS.find((p) => p.key === key)!;

	const TITLES: Record<PartKey, () => string> = {
		fe: () => m.model_fearedevent_plural(),
		ro: () => m.model_roto_plural(),
		sh: () => m.model_stakeholder_plural(),
		ss: () => m.model_strategicscenario_plural(),
		os: () => m.model_operationalscenario_plural()
	};
	const SINGULAR: Record<PartKey, () => string> = {
		fe: () => m.model_fearedevent(),
		ro: () => m.model_roto(),
		sh: () => m.model_stakeholder(),
		ss: () => m.model_strategicscenario(),
		os: () => m.model_operationalscenario()
	};
	const HINTS: Record<PartKey, () => string> = {
		fe: () => m.eb_fe_hint(),
		ro: () => m.eb_ro_hint(),
		sh: () => m.eb_sh_hint(),
		ss: () => m.eb_ss_hint(),
		os: () => m.eb_os_hint()
	};
	const WORKSHOPS = [
		{ n: 1, title: () => m.eb_w1(), body: () => m.eb_w1_body(), parts: ['fe'] },
		{ n: 2, title: () => m.eb_w2(), body: () => m.eb_w2_body(), parts: ['ro'] },
		{ n: 3, title: () => m.eb_w3(), body: () => m.eb_w3_body(), parts: ['sh', 'ss'] },
		{ n: 4, title: () => m.eb_w4(), body: () => m.eb_w4_body(), parts: ['os'] }
	] as const satisfies readonly {
		n: number;
		title: () => string;
		body: () => string;
		parts: readonly PartKey[];
	}[];

	function scaleName(scale: Scale, value: unknown): string {
		return typeof value === 'number' && value >= 0
			? (scale[value]?.name ?? String(value))
			: m.risk_not_rated();
	}

	const added = (close: () => void) => (msg: { text: string }) => {
		close();
		toast.success(msg.text);
	};

	const treated = () => {
		return async ({
			result,
			update
		}: {
			result: { type: string; data?: Record<string, unknown> };
			update: () => Promise<void>;
		}) => {
			if (result.type === 'success' && result.data?.treated) {
				toast.success(
					m.eb_treated({
						created: Number(result.data.created ?? 0),
						updated: Number(result.data.updated ?? 0)
					})
				);
			}
			await update();
		};
	};
	const rated = () => {
		return async ({ update }: { update: (options?: { reset?: boolean }) => Promise<void> }) => {
			await update({ reset: false });
		};
	};
</script>

{#key data.obj.id}
	<DetailView urlModel="ebios-studies" obj={data.obj} choices={data.choices}>
		{#if actionError}
			<ErrorBanner messages={actionError} />
		{/if}

		{#each WORKSHOPS as w (w.n)}
			<section aria-labelledby="ws-{w.n}" class="card min-w-0">
				<div class="border-b border-border px-4 py-3">
					<h2 id="ws-{w.n}" class="text-base font-semibold text-text">{w.title()}</h2>
					<p class="mt-1 text-sm text-text-muted">{w.body()}</p>
				</div>
				{#if w.n === 1}
					<dl class="grid grid-cols-1 gap-4 border-b border-border p-4 text-sm sm:grid-cols-3">
						<div>
							<dt class="text-text-muted">{m.eb_assets()}</dt>
							<dd class="text-text">
								{((data.obj.assets as Ref[]) ?? []).map((a) => a.str).join(', ') || m.none()}
							</dd>
						</div>
						<div>
							<dt class="text-text-muted">{m.eb_baseline()}</dt>
							<dd class="text-text">
								{#each (data.obj.compliance_assessments as Ref[]) ?? [] as audit, i (audit.id)}
									{#if i},
									{/if}<a class="link" href="/compliance-assessments/{audit.id}">{audit.str}</a>
								{:else}
									{m.none()}
								{/each}
							</dd>
						</div>
						<div>
							<dt class="text-text-muted">{m.eb_baseline_notes()}</dt>
							<dd class="break-words whitespace-pre-line text-text">
								{data.obj.baseline_notes || m.none()}
							</dd>
						</div>
					</dl>
					{#if rights.change}
						<p class="border-b border-border px-4 py-2 text-sm text-text-muted">
							{m.eb_scope_edit()}
							<a class="link" href="/ebios-studies/{data.obj.id}/edit">{m.edit()}</a>
						</p>
					{/if}
				{/if}
				{#each w.parts as key (key)}
					{@render partBlock(
						part(key),
						getModel(part(key).urlModel)!,
						data.parts[key],
						data.createForms[key]
					)}
				{/each}
			</section>
		{/each}

		<section aria-labelledby="ws-5" class="card p-4">
			<h2 id="ws-5" class="text-base font-semibold text-text">{m.eb_w5()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.eb_w5_body()}</p>
			{#if linked}
				<p class="mt-3 text-sm text-text">
					{m.eb_linked()}
					<a class="link font-medium" href="/risk-assessments/{linked.id}">{linked.str}</a>
				</p>
			{/if}
			{#if rights.risk_assessment}
				<form method="POST" action="?/treat" class="mt-4" {@attach fromAction(enhance, () => treated)}>
					<button type="submit" class="btn-primary">{linked ? m.eb_treat_again() : m.eb_treat()}</button>
				</form>
			{/if}
		</section>
	</DetailView>
{/key}

{#snippet partBlock(p: Part, def: ModelDef, rows: ApiObject[] | null, createForm: CreateForm)}
	<div class="min-w-0 border-b border-border last:border-0">
		<div class="flex flex-wrap items-center justify-between gap-2 px-4 pt-4 pb-2">
			<div>
				<h3 class="text-sm font-semibold text-text">{TITLES[p.key]()}</h3>
				<p class="text-xs text-text-muted">{HINTS[p.key]()}</p>
			</div>
			{#if createForm}
				<button
					type="button"
					class="btn-secondary h-8"
					aria-expanded={drawers.active === `add-${p.key}`}
					aria-controls="add-{p.key}"
					onclick={() => toggleDrawer(`add-${p.key}`)}
				>
					{m.add_model({ name: inSentence(SINGULAR[p.key]()) })}
				</button>
			{/if}
		</div>
		{#if createForm}
			<InlineDrawer id="add-{p.key}" title={m.add_model({ name: inSentence(SINGULAR[p.key]()) })}>
				{#snippet children({ close })}
					<ModelForm
						urlModel={p.urlModel}
						mode="create"
						data={createForm}
						action="?/create_{p.key}"
						choices={data.choices}
						refs={{ [String(data.obj.id)]: String(data.obj.name) }}
						optionsQuery={{
							feared_events: studyQuery,
							ro_to: studyQuery,
							stakeholders: studyQuery,
							strategic_scenario: studyQuery
						}}
						sticky
						oncancel={close}
						onsaved={added(close)}
					/>
				{/snippet}
			</InlineDrawer>
		{/if}
		{#if !rows}
			<div class="p-4">
				<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if rows.length === 0}
			<p class="px-4 pb-4 text-sm text-text-muted">{m.eb_none_yet()}</p>
		{:else}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-y border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_ref_id()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{def.columns[1]?.label() ?? m.f_name()}</th>
							{#if p.key === 'fe' || p.key === 'ss'}
								<th scope="col" class="h-10 px-4 font-medium">{m.eb_severity()}</th>
							{/if}
							{#if p.key === 'os'}
								<th scope="col" class="h-10 px-4 font-medium">{m.eb_likelihood()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.eb_severity()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.eb_risk_level()}</th>
							{/if}
							{#each shownColumns(def) as col (col.field)}
								<th scope="col" class="h-10 px-4 font-medium">{col.label()}</th>
							{/each}
						</tr>
					</thead>
					<tbody>
						{#each rows as row (row.id)}
							<tr class="border-b border-border last:border-0">
								<td class="h-11 px-4 text-text">{row.ref_id || m.none()}</td>
								<td class="h-11 px-4">
									<a class="link font-medium" href="/{p.urlModel}/{row.id}">{row.name}</a>
								</td>
								{#if p.key === 'fe'}
									<td class="h-11 px-4">
										{@render rating(p.urlModel, row, 'gravity', scales.impact)}
									</td>
								{:else if p.key === 'ss'}
									<td class="h-11 px-4 text-text">{scaleName(scales.impact, row.gravity)}</td>
								{:else if p.key === 'os'}
									<td class="h-11 px-4">
										{@render rating(p.urlModel, row, 'likelihood', scales.probability)}
									</td>
									<td class="h-11 px-4 text-text">{scaleName(scales.impact, row.gravity)}</td>
									<td class="h-11 px-4"><RiskLevelChip level={row.risk_level as RiskLevel | null} /></td>
								{/if}
								{#each shownColumns(def) as col (col.field)}
									<td class="h-11 px-4 text-text">{formatValue(col, row[col.field], data.choices)}</td>
								{/each}
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
	</div>
{/snippet}

{#snippet rating(urlModel: string, row: ApiObject, field: 'gravity' | 'likelihood', scale: Scale)}
	{#if data.canRate}
		<form method="POST" action="?/rate" {@attach fromAction(enhance, () => rated)}>
			<input type="hidden" name="part" value={urlModel} />
			<input type="hidden" name="row" value={row.id} />
			<select
				name="value"
				class="input h-8 min-w-28"
				aria-label="{field === 'gravity' ? m.eb_severity() : m.eb_likelihood()}: {row.name}"
				value={String(row[field])}
				onchange={(e) => e.currentTarget.form?.requestSubmit()}
			>
				<option value="-1">{m.risk_not_rated()}</option>
				{#each scale as item (item.id)}
					<option value={String(item.id)}>{item.name}</option>
				{/each}
			</select>
		</form>
	{:else}
		<span class="text-text">{scaleName(scale, row[field])}</span>
	{/if}
{/snippet}

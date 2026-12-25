<script lang="ts">
	import { untrack } from 'svelte';
	import { fromAction } from 'svelte/attachments';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash from '@lucide/svelte/icons/trash-2';
	import type { EChartsOption } from 'echarts';
	import { enhance } from '$app/forms';
	import { beforeNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import MetricTile from '#lib/components/MetricTile.svelte';
	import ChartPanel from '#lib/components/charts/ChartPanel.svelte';
	import EChart from '#lib/components/charts/EChart.svelte';
	import AutocompleteSelect from '#lib/components/fields/AutocompleteSelect.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import type { Ref } from '#lib/types.ts';
	import { getModel, labelOf, URL_MODELS, type ModelDef } from '#lib/utils/crud.ts';
	import { axisStyle, base, type ChartTokens } from '#lib/utils/executive.ts';
	import { formatDay } from '#lib/utils/format.ts';
	import { draftOf, formatMetric, payloadOf, type FilterSpec, type MetricDraft } from '#lib/utils/metrics.ts';

	/**
	 * R3-5: one metric. Its definition (a list, how its rows are counted, summed or averaged, and the
	 * list's own filters), its value now with its target, and its daily history over its domain.
	 */
	let { data, form } = $props();

	const metric = $derived(data.metric);
	const domains = $derived(page.data.domains as Ref[]);
	const initial = () => draftOf(data.metric, data.defaultFolder || domains[0]?.id || '');
	let draft = $state<MetricDraft>(untrack(initial));
	let saved = $state(untrack(() => JSON.stringify(payloadOf(initial()))));
	let lastSource = untrack(() => draft.source);
	$effect(() => {
		void data.metric;
		untrack(() => {
			draft = initial();
			saved = JSON.stringify(payloadOf(draft));
			lastSource = draft.source;
		});
	});
	// Another list has other filters and fields: a change of source starts them afresh.
	$effect(() => {
		const key = draft.source;
		untrack(() => {
			if (key === lastSource) return;
			lastSource = key;
			draft.filters = [];
			draft.field = '';
		});
	});
	const payload = $derived(JSON.stringify(payloadOf(draft)));
	const dirty = $derived(payload !== saved);
	const disabled = $derived(!data.canChange);
	const fieldErrors = $derived((form?.fieldErrors ?? {}) as Record<string, string[]>);
	const errors = $derived((form?.errors ?? null) as string[] | null);
	let submitting = $state(false);

	beforeNavigate((nav) => {
		if (dirty && !submitting && !confirm(m.fc_leave_unsaved())) nav.cancel();
	});
	$effect(() => {
		if (page.url.searchParams.get('created')) untrack(() => toast.success(m.mt_created()));
	});

	const source = $derived(data.sources.find((s) => s.key === draft.source));
	const specOf = (id: string): FilterSpec | undefined => source?.filters.find((f) => f.id === id);
	const unused = $derived(
		(source?.filters ?? []).filter((f) => !draft.filters.some((row) => row.id === f.id))
	);
	/** A related filter searches the list of that object, through the registry. */
	const relatedDef = (model?: string) =>
		URL_MODELS.map((u) => getModel(u)).find((d) => d?.model === model) ?? null;

	/** A row starts with a value its control can bind to: yes for a switch, empty text for text. */
	const startValues = (spec?: FilterSpec): string[] =>
		spec?.kind === 'boolean' ? ['true'] : spec?.kind === 'choice' || spec?.kind === 'related' ? [] : [''];
	function addFilter() {
		const next = unused[0];
		if (next) draft.filters = [...draft.filters, { id: next.id, values: startValues(next) }];
	}
	function removeFilter(i: number) {
		draft.filters = draft.filters.filter((_, j) => j !== i);
	}
	function toggle(i: number, value: string, on: boolean) {
		const row = draft.filters[i]!;
		row.values = on ? [...row.values, value] : row.values.filter((v) => v !== value);
	}

	const AGGREGATES = [
		{ value: 'count', label: m.mt_agg_count() },
		{ value: 'sum', label: m.mt_agg_sum() },
		{ value: 'avg', label: m.mt_agg_avg() }
	];
	const DIRECTIONS = [
		{ value: 'higher', label: m.mt_dir_higher() },
		{ value: 'lower', label: m.mt_dir_lower() }
	];

	const history = $derived(metric?.history ?? []);
	function historyOption(t: ChartTokens): EChartsOption {
		const line = {
			name: metric?.name ?? '',
			type: 'line' as const,
			showSymbol: history.length < 2,
			symbolSize: 8,
			lineStyle: { width: 2, color: t.series1 },
			itemStyle: { color: t.series1 },
			data: history.map((p) => [p.date, p.value])
		};
		const target =
			metric?.target === null || metric?.target === undefined
				? []
				: [
						{
							name: m.mt_target(),
							type: 'line' as const,
							showSymbol: false,
							lineStyle: { width: 2, color: t.neutral, type: 'dashed' as const },
							itemStyle: { color: t.neutral },
							data: history.map((p) => [p.date, metric.target])
						}
					];
		return {
			...base(t),
			legend: target.length ? base(t).legend : { show: false },
			grid: { top: target.length ? 40 : 16, right: 16, bottom: 24, left: 48 },
			tooltip: {
				...base(t).tooltip,
				trigger: 'axis',
				axisPointer: { type: 'line', lineStyle: { color: t.muted } }
			},
			xAxis: { type: 'time', ...axisStyle(t), splitLine: { show: false } },
			yAxis: { type: 'value', ...axisStyle(t) },
			series: [line, ...target]
		};
	}

	const submit: NonNullable<Parameters<typeof enhance>[1]> = () => {
		submitting = true;
		return async ({ result, update }) => {
			await update({ reset: false });
			submitting = false;
			if (result.type === 'success') toast.success(m.mt_saved());
		};
	};
	const onDelete: NonNullable<Parameters<typeof enhance>[1]> = ({ cancel }) => {
		if (!confirm(m.delete_title({ name: metric?.name ?? '' }))) {
			cancel();
			return;
		}
		submitting = true;
		return async ({ update }) => {
			await update();
			submitting = false;
		};
	};
</script>

<div class="flex max-w-6xl flex-col gap-4">
	{#if metric}
		<div class="grid items-start gap-4 lg:grid-cols-[18rem_1fr]">
			<MetricTile {metric} />
			{#if metric.history === null}
				<section class="card p-6">
					<p class="text-sm text-text-muted">{m.mt_history_hidden()}</p>
				</section>
			{:else}
				<ChartPanel
					id="mt-history"
					title={m.mt_history()}
					description={m.mt_history_hint({ domain: metric.folder.str })}
					empty={history.length === 0}
					emptyText={m.mt_history_empty()}
				>
					{#snippet chart()}
						<EChart option={historyOption} label={m.mt_history_label({ name: metric.name })} />
					{/snippet}
					{#snippet table()}
						<table class="w-full text-left text-sm">
							<thead class="border-b border-border text-text-muted">
								<tr>
									<th scope="col" class="h-9 pr-4 font-medium">{m.mt_date()}</th>
									<th scope="col" class="h-9 font-medium">{m.mt_value()}</th>
								</tr>
							</thead>
							<tbody>
								{#each history as p (p.date)}
									<tr class="border-b border-border last:border-0">
										<td class="h-9 pr-4 text-text">{formatDay(p.date)}</td>
										<td class="h-9 text-text tabular-nums">{formatMetric(p.value, metric.unit)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					{/snippet}
				</ChartPanel>
			{/if}
		</div>
	{:else}
		<p class="hint max-w-3xl">{m.mt_intro()}</p>
	{/if}

	{#if errors}<ErrorBanner messages={errors} />{/if}

	<section class="card" aria-labelledby="mt-def-heading">
		<h2 id="mt-def-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.mt_definition()}
		</h2>
		<div class="flex flex-col gap-4 p-4">
			<div class="grid gap-4 sm:grid-cols-2">
				<TextField
					name="name"
					label={m.f_name()}
					required
					bind:value={draft.name}
					errors={fieldErrors.name}
					{disabled}
				/>
				<Select
					name="folder"
					label={m.f_folder()}
					required
					hint={m.mt_domain_hint()}
					bind:value={draft.folder}
					options={domains.map((d) => ({ value: d.id, label: d.str }))}
					errors={fieldErrors.folder}
				/>
			</div>
			<TextArea name="description" label={m.f_description()} rows={2} bind:value={draft.description} />
			<div class="grid gap-4 sm:grid-cols-3">
				<Select
					name="source"
					label={m.mt_source()}
					required
					bind:value={draft.source}
					options={data.sources.map((s) => ({ value: s.key, label: s.label }))}
					errors={fieldErrors.source}
				/>
				<Select
					name="aggregate"
					label={m.mt_aggregate()}
					bind:value={draft.aggregate}
					options={AGGREGATES}
					errors={fieldErrors.aggregate}
				/>
				{#if draft.aggregate !== 'count'}
					<Select
						name="field"
						label={m.mt_field()}
						required
						bind:value={draft.field}
						options={[
							{ value: '', label: m.mt_choose_field() },
							...(source?.fields ?? []).map((f) => ({ value: f.id, label: f.label }))
						]}
						errors={fieldErrors.field}
					/>
				{/if}
			</div>

			<fieldset class="flex flex-col gap-3 rounded-md border border-border p-4">
				<legend class="px-1 text-sm font-semibold text-text">{m.mt_filters()}</legend>
				<p class="hint">{m.mt_filters_hint()}</p>
				{#each draft.filters as row, i (row.id)}
					{@render filterRow(i, specOf(row.id))}
				{/each}
				{#if fieldErrors.filters}<p class="field-error">{fieldErrors.filters.join(' ')}</p>{/if}
				{#if unused.length && !disabled}
					<div>
						<button type="button" class="btn-secondary" onclick={addFilter}>
							<Plus aria-hidden="true" class="size-4" />
							{m.mt_add_filter()}
						</button>
					</div>
				{/if}
			</fieldset>

			<div class="grid gap-4 sm:grid-cols-3">
				<TextField
					name="target"
					inputmode="decimal"
					label={m.mt_target()}
					hint={m.mt_target_hint()}
					bind:value={draft.target}
					errors={fieldErrors.target}
					{disabled}
				/>
				<Select name="direction" label={m.mt_direction()} bind:value={draft.direction} options={DIRECTIONS} />
				<TextField
					name="unit"
					label={m.mt_unit()}
					placeholder={m.mt_unit_placeholder()}
					maxlength={20}
					bind:value={draft.unit}
					{disabled}
				/>
			</div>
			<Checkbox
				name="on_dashboard"
				label={m.mt_on_dashboard()}
				hint={m.mt_on_dashboard_hint()}
				bind:checked={draft.on_dashboard}
			/>
		</div>
	</section>

	{#if data.canDelete}
		<section class="card flex flex-wrap items-center gap-4 p-4" aria-labelledby="mt-delete-heading">
			<div class="flex-1">
				<h2 id="mt-delete-heading" class="text-base font-semibold text-text">{m.mt_delete_title()}</h2>
				<p class="hint">{m.mt_delete_hint()}</p>
			</div>
			<form method="POST" action="?/delete" {@attach fromAction(enhance, () => onDelete)}>
				<button type="submit" class="btn-danger">
					<Trash aria-hidden="true" class="size-4" />
					{m.action_delete()}
				</button>
			</form>
		</section>
	{/if}

	{#if data.canChange}
		<form
			method="POST"
			action="?/save"
			class={[
				'sticky bottom-0 z-20 flex items-center justify-end gap-2 rounded-lg border border-border bg-surface/95 px-4 py-3 shadow-[0_-2px_8px_rgb(12_26_58/0.06)] backdrop-blur',
				!dirty && 'opacity-80'
			]}
			{@attach fromAction(enhance, () => submit)}
		>
			<input type="hidden" name="payload" value={payload} />
			<p class="mr-auto text-sm text-text-muted" role="status">{dirty ? m.fc_unsaved() : m.fc_all_saved()}</p>
			{#if metric}
				<button
					type="button"
					class="btn-secondary"
					disabled={!dirty || submitting}
					onclick={() => (draft = initial())}
				>
					{m.fc_discard()}
				</button>
			{/if}
			<button type="submit" class="btn-primary" disabled={(!dirty && Boolean(metric)) || submitting}>
				{submitting ? m.saving() : metric ? m.save() : m.mt_create()}
			</button>
		</form>
	{/if}
</div>

{#snippet filterRow(i: number, spec: FilterSpec | undefined, row = draft.filters[i]!)}
	<div class="flex flex-wrap items-start gap-3 rounded-md bg-page p-3">
		<div class="w-56">
			<label class="label" for="mt-filter-{i}">{m.mt_filter_name({ n: i + 1 })}</label>
			<select
				id="mt-filter-{i}"
				class="input"
				value={row.id}
				onchange={(e) => {
					row.id = e.currentTarget.value;
					row.values = startValues(specOf(row.id));
				}}
				{disabled}
			>
				{#each [...(spec ? [spec] : []), ...unused] as f (f.id)}
					<option value={f.id}>{f.label}</option>
				{/each}
			</select>
		</div>
		<div class="min-w-56 flex-1">
			{#if spec?.kind === 'choice'}
				<fieldset>
					<legend class="label">{m.mt_filter_values({ name: spec.label })}</legend>
					<div class="flex flex-wrap gap-x-4 gap-y-2">
						{#each spec.choices ?? [] as c (c.value)}
							<label class="inline-flex items-center gap-2 text-sm text-text">
								<input
									type="checkbox"
									class="size-4 accent-primary"
									checked={row.values.includes(String(c.value))}
									onchange={(e) => toggle(i, String(c.value), e.currentTarget.checked)}
									{disabled}
								/>
								{c.label}
							</label>
						{/each}
					</div>
				</fieldset>
			{:else if spec?.kind === 'boolean'}
				<Select
					name="filter-{i}"
					label={m.mt_filter_values({ name: spec.label })}
					bind:value={row.values[0]}
					options={[
						{ value: 'true', label: m.yes() },
						{ value: 'false', label: m.no() }
					]}
				/>
			{:else if spec?.kind === 'related' && relatedDef(spec.model)}
				{@render relatedFilter(i, spec.label, relatedDef(spec.model)!)}
			{:else}
				<TextField
					name="filter-{i}"
					label={m.mt_filter_values({ name: spec?.label ?? row.id })}
					bind:value={row.values[0]}
					{disabled}
				/>
			{/if}
		</div>
		{#if !disabled}
			<button
				type="button"
				class="btn-ghost mt-6 h-9"
				aria-label={m.mt_remove_filter({ name: spec?.label ?? row.id })}
				title={m.mt_remove_filter({ name: spec?.label ?? row.id })}
				onclick={() => removeFilter(i)}
			>
				<Trash aria-hidden="true" class="size-4" />
			</button>
		{/if}
	</div>
{/snippet}

{#snippet relatedFilter(i: number, label: string, def: ModelDef)}
	<AutocompleteSelect
		name="filter-{i}"
		label={m.mt_filter_values({ name: label })}
		multiple
		endpoint="/fe-api/{def.endpoint}/"
		toOption={(o) => ({ value: String(o.id), label: labelOf(def, o) })}
		bind:value={draft.filters[i]!.values}
	/>
{/snippet}

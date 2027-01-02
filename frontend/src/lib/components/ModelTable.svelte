<script lang="ts">
	import type { Snippet } from 'svelte';
	import Eye from '@lucide/svelte/icons/eye';
	import Plus from '@lucide/svelte/icons/plus';
	import ListFilter from '@lucide/svelte/icons/list-filter';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { goto } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import { inSentence } from '#lib/utils/case.ts';
	import { getModel, labelOf, rowCan, type ColumnDef, type UrlModel } from '#lib/utils/crud.ts';
	import { formatValue, valueAt, withoutEmails } from '#lib/utils/format.ts';
	import type { RiskLevel } from '#lib/utils/risk.ts';
	import RiskLevelChip from './RiskLevelChip.svelte';
	import StatusBadge from './StatusBadge.svelte';
	import type { ApiObject, Choice, Page } from '#lib/types.ts';
	import EmptyState from './EmptyState.svelte';
	import ErrorBanner from './ErrorBanner.svelte';
	import LoadingSkeleton from './LoadingSkeleton.svelte';
	import DeleteConfirmModal from './Modals/DeleteConfirmModal.svelte';
	import { drawers, openDrawer, toggleDrawer } from '#lib/utils/drawers.svelte.ts';
	import { applySchema, type FormSchema } from '#lib/utils/formSchema.ts';

	/** The generic list (Spec §11.2): server search, filters, sort and pagination through the URL. */
	let {
		urlModel,
		rows,
		loadError,
		choices = {},
		filterOptions = {},
		permissions,
		canAdd,
		exportHref,
		zipHref = null,
		ignoredFilters = [],
		addId = 'create-drawer',
		creator,
		schema = null
	}: {
		urlModel: UrlModel;
		rows: Page<ApiObject> | null;
		loadError?: string | null;
		choices?: Record<string, Choice[]>;
		filterOptions?: Record<string, Choice[]>;
		permissions: Record<string, string[]>;
		canAdd: boolean;
		/** The current filtered list as CSV (FR-RPT-03). */
		exportHref: string;
		/** R2-6 evidences: the same rows as a zip of their latest files. */
		zipHref?: string | null;
		/** URL filters the server did not apply (a domain the user can't see): no chip for them. */
		ignoredFilters?: string[];
		/** The inline creation drawer the Add button opens (release 2, request 1). */
		addId?: string;
		/** The drawer itself, between the toolbar and the rows, so it pushes the rows down. */
		creator?: Snippet;
		/** The module's form definition (release 2): column labels follow renamed fields. */
		schema?: FormSchema | null;
	} = $props();
	const addOpen = $derived(drawers.active === addId);

	const def = $derived(applySchema(getModel(urlModel)!, schema));
	const params = $derived(page.url.searchParams);
	const limit = $derived(Number(params.get('limit') ?? 50) || 50);
	/** Page sizes offered (UAT-UI-06); a size set in the URL is kept in the list. */
	const PAGE_SIZES = $derived([...new Set([25, 50, 100, 200, limit])].sort((a, b) => a - b));
	const offset = $derived(Number(params.get('offset') ?? 0) || 0);
	const ordering = $derived(params.get('ordering') ?? def.defaultOrdering ?? '');
	const activeFilters = $derived(
		def.filters.filter((f) => params.get(f.field) && !ignoredFilters.includes(f.field))
	);
	const loading = $derived(navigating.to?.url.pathname === page.url.pathname);
	/** The first filters stay in the toolbar; the rest open under "More filters" (UI review). */
	const SHOWN_FILTERS = 2;
	/** Filters with a control; a hidden one is set only by a link from another page. */
	const controlFilters = $derived(def.filters.filter((f) => !f.hidden));
	const mainFilters = $derived(controlFilters.slice(0, SHOWN_FILTERS));
	const moreFilters = $derived(controlFilters.slice(SHOWN_FILTERS));
	const moreActive = $derived(moreFilters.filter((f) => params.get(f.field)).length);
	let moreOpen = $state(false);
	// Open while one of its filters is set, so what narrows the list is never hidden.
	const showMore = $derived(moreOpen || moreActive > 0);

	let search = $state(page.url.searchParams.get('search') ?? '');
	let timer: ReturnType<typeof setTimeout> | undefined;
	let deleting = $state<{ id: string; name: string } | null>(null);
	let deleteOpen = $state(false);

	function navigate(changes: Record<string, string | null>) {
		const url = new URL(page.url.href);
		for (const [key, value] of Object.entries(changes)) {
			if (value === null || value === '') url.searchParams.delete(key);
			else url.searchParams.set(key, value);
		}
		if (!('offset' in changes)) url.searchParams.delete('offset');
		void goto(url, { reset: false, replace: 'search' in changes });
	}

	/** Back to the whole list: every filter and the search (the empty state's way out, NFR-UX-01). */
	function clearAll() {
		search = '';
		navigate({ ...noFilters(), search: null });
	}

	function onSearch() {
		clearTimeout(timer);
		timer = setTimeout(() => navigate({ search }), 300);
	}

	function sortState(key: string | undefined): 'ascending' | 'descending' | 'none' {
		if (!key) return 'none';
		if (ordering === key) return 'ascending';
		if (ordering === `-${key}`) return 'descending';
		return 'none';
	}

	function toggleSort(key: string) {
		navigate({ ordering: ordering === key ? `-${key}` : key });
	}

	/** Every filter off, with the readable text a hidden filter carries. */
	function noFilters(): Record<string, null> {
		return Object.fromEntries(
			def.filters.flatMap((x) => [[x.field, null], ...(x.shownAs ? [[x.shownAs, null]] : [])])
		);
	}

	function filterLabel(field: string, value: string): string {
		const f = def.filters.find((x) => x.field === field);
		if (f?.shownAs) return params.get(f.shownAs) || value;
		if (f?.kind === 'bool') return value === 'true' ? m.yes() : m.no();
		const list = f?.kind === 'choice' ? choices[f.choices ?? ''] : filterOptions[field];
		return list?.find((c) => String(c.value) === value)?.label ?? value;
	}

	/** Where a row opens: its detail page, or the page that manages it (`openAt`). */
	function rowHref(row: ApiObject): string {
		return def.openAt ? def.openAt(row) : `/${urlModel}/${row.id}`;
	}

	/** In a list a person is their name; the email stays on the detail page. */
	function cellText(col: ColumnDef, row: ApiObject): string {
		const text = formatValue(col, valueAt(row, col.field), choices);
		return col.kind === 'fk' || col.kind === 'm2m' ? withoutEmails(text) : text;
	}

	/** `status`, or a status worked out from it (`effective_status`). */
	const isStatus = (col: ColumnDef) => /(^|_)status$/.test(col.field) && col.kind === 'choice';

	/**
	 * Free text wraps (and keeps room for a few words); names wrap between words; short
	 * values (dates, numbers, choices) stay on one line.
	 */
	function cellWidth(col: ColumnDef, i: number): string {
		if (i === 0) return 'whitespace-nowrap';
		if (!col.kind || col.kind === 'text') return 'min-w-44';
		if (col.kind === 'm2m' || col.kind === 'fk') return 'min-w-32';
		return 'whitespace-nowrap';
	}

	/** The warning word, unless the badge already says it ("Expired (expired)"). */
	function dangerSuffix(col: ColumnDef, row: ApiObject): string {
		const label = col.danger?.label() ?? '';
		return isStatus(col) && cellText(col, row).toLowerCase() === label.toLowerCase() ? '' : label;
	}

	/** A click anywhere on a row opens it; links and buttons in the row keep their own action. */
	function openRow(event: MouseEvent, row: ApiObject) {
		const target = event.target as HTMLElement;
		if (target.closest('a, button, input, select, label') || window.getSelection()?.toString()) return;
		void goto(rowHref(row));
	}

	/** A column whose `danger` flag is set on this row (e.g. an overdue ETA). */
	function flagged(col: ColumnDef, row: ApiObject): boolean {
		return Boolean(col.danger && row[col.danger.field]);
	}

	const from = $derived(rows && rows.count ? offset + 1 : 0);
	const to = $derived(rows ? Math.min(offset + rows.results.length, rows.count) : 0);
</script>

<section aria-label={def.plural()} class="card">
	<div class="flex flex-wrap items-end gap-3 border-b border-border p-4">
		{#if def.search}
			<div class="w-full sm:w-64">
				<label class="sr-only" for="list-search">{m.search_placeholder({ name: def.plural() })}</label>
				<input
					id="list-search"
					type="search"
					class="input"
					placeholder={m.search_placeholder({ name: def.plural() })}
					bind:value={search}
					oninput={onSearch}
				/>
			</div>
		{/if}
		{#snippet filterSelect(filter: (typeof def.filters)[number])}
			<div>
				<label class="sr-only" for="filter-{filter.field}">{m.filter_by({ name: filter.label() })}</label>
				<select
					id="filter-{filter.field}"
					class="input w-44"
					value={params.get(filter.field) ?? ''}
					onchange={(e) => navigate({ [filter.field]: e.currentTarget.value })}
				>
					<option value="">{filter.label()}</option>
					{#if filter.kind === 'bool'}
						<option value="true">{m.yes()}</option>
						<option value="false">{m.no()}</option>
					{:else}
						{#each (filter.kind === 'choice' ? choices[filter.choices ?? ''] : filterOptions[filter.field]) ?? [] as option (option.value)}
							<option value={option.value}>{option.label}</option>
						{/each}
					{/if}
				</select>
			</div>
		{/snippet}
		{#each mainFilters as filter (filter.field)}
			{@render filterSelect(filter)}
		{/each}
		{#if moreFilters.length}
			<button
				type="button"
				class="btn-secondary"
				aria-expanded={showMore}
				aria-controls="list-more-filters"
				onclick={() => (moreOpen = !showMore)}
			>
				<ListFilter aria-hidden="true" class="size-4" />
				{m.more_filters()}
				{#if moreActive}
					<span class="rounded-full bg-primary px-1.5 text-xs text-on-primary">{moreActive}</span>
				{/if}
			</button>
		{/if}
		<div class="ml-auto flex items-center gap-2">
			{#if rows?.count}
				<a class="btn-secondary" href={exportHref} download>{m.export_csv()}</a>
				{#if zipHref}<a class="btn-secondary" href={zipHref} download>{m.export_zip()}</a>{/if}
			{/if}
			{#if canAdd}
				<button
					type="button"
					class="btn-primary"
					aria-expanded={addOpen}
					aria-controls={addId}
					onclick={() => toggleDrawer(addId)}
				>
					<Plus aria-hidden="true" class={['size-4 transition-transform', addOpen && 'rotate-45']} />
					{m.add_model({ name: inSentence(def.singular()) })}
				</button>
			{/if}
		</div>
		{#if moreFilters.length && showMore}
			<div id="list-more-filters" class="flex w-full flex-wrap items-end gap-3">
				{#each moreFilters as filter (filter.field)}
					{@render filterSelect(filter)}
				{/each}
			</div>
		{/if}
		{#if activeFilters.length}
			<ul class="flex w-full flex-wrap items-center gap-2" aria-label={m.active_filters()}>
				{#each activeFilters as f (f.field)}
					<li
						class="inline-flex h-7 items-center gap-1 rounded-sm bg-primary-subtle px-2 text-sm text-primary-hover"
					>
						{f.label()}: {filterLabel(f.field, params.get(f.field) ?? '')}
						<button
							type="button"
							class="inline-flex size-6 cursor-pointer items-center justify-center rounded-sm hover:bg-surface"
							aria-label="{m.remove()} {f.label()}"
							onclick={() => navigate({ [f.field]: null, ...(f.shownAs ? { [f.shownAs]: null } : {}) })}
						>
							×
						</button>
					</li>
				{/each}
				<li>
					<button type="button" class="link text-sm" onclick={() => navigate(noFilters())}>
						{m.clear_filters()}
					</button>
				</li>
			</ul>
		{/if}
	</div>

	{#if canAdd}{@render creator?.()}{/if}

	{#if loadError}
		<div class="p-4">
			<ErrorBanner messages={loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
		</div>
	{:else if loading || !rows}
		<LoadingSkeleton />
	{:else if rows.results.length === 0}
		{#if params.get('search') || activeFilters.length}
			<EmptyState title={m.empty_title({ name: def.plural().toLowerCase() })} body={m.empty_filtered()}>
				{#snippet action()}
					<button type="button" class="btn-secondary" onclick={clearAll}>{m.clear_filters()}</button>
				{/snippet}
			</EmptyState>
		{:else}
			<EmptyState
				title={m.empty_title({ name: def.plural().toLowerCase() })}
				body={canAdd ? m.empty_can_add() : m.empty_cannot_add()}
			>
				{#snippet action()}
					{#if canAdd && !addOpen}<button type="button" class="btn-primary" onclick={() => openDrawer(addId)}>
							{m.add_model({ name: inSentence(def.singular()) })}
						</button>{/if}
				{/snippet}
			</EmptyState>
		{/if}
	{:else}
		<div class="relative overflow-x-auto">
			<table class="w-full text-left text-sm">
				<thead class="border-b border-border bg-page text-text-muted">
					<tr>
						{#each def.columns as col (col.field)}
							<th
								scope="col"
								class="h-10 px-4 font-medium whitespace-nowrap"
								aria-sort={col.sort ? sortState(col.sort) : undefined}
							>
								{#if col.sort}
									<button
										type="button"
										class="inline-flex cursor-pointer items-center gap-1 hover:text-text"
										onclick={() => toggleSort(col.sort ?? '')}
										aria-label={m.sort_by({ column: col.label() })}
									>
										{col.label()}
										<span aria-hidden="true">
											{sortState(col.sort) === 'ascending'
												? '↑'
												: sortState(col.sort) === 'descending'
													? '↓'
													: '↕'}
										</span>
									</button>
								{:else}
									{col.label()}
								{/if}
							</th>
						{/each}
						<th scope="col" class="sticky right-0 h-10 bg-page px-4 text-right font-medium">
							<span class="sr-only">{m.actions()}</span>
						</th>
					</tr>
				</thead>
				<tbody>
					{#each rows.results as row (row.id)}
						<tr
							class="group cursor-pointer border-b border-border last:border-0 hover:bg-page"
							onclick={(e) => openRow(e, row)}
						>
							{#each def.columns as col, i (col.field)}
								<td
									class={[
										'h-11 px-4',
										cellWidth(col, i),
										flagged(col, row) && !isStatus(col) ? 'font-medium text-danger-text' : 'text-text'
									]}
								>
									{#if i === 0}
										<a class="link font-medium" href={rowHref(row)}>{cellText(col, row)}</a>
									{:else if col.kind === 'risk'}
										<RiskLevelChip level={valueAt(row, col.field) as RiskLevel | null} />
									{:else if isStatus(col) && valueAt(row, col.field)}
										<StatusBadge value={valueAt(row, col.field)} label={cellText(col, row)} />
									{:else}
										{cellText(col, row)}
									{/if}
									{#if flagged(col, row) && dangerSuffix(col, row)}
										<span class="ml-1 font-medium text-danger-text">({dangerSuffix(col, row)})</span>
									{/if}
								</td>
							{/each}
							<!-- Pinned to the right edge, so a wide table never scrolls its actions away. -->
							<td
								class="sticky right-0 h-11 bg-surface px-4 shadow-[-8px_0_8px_-8px_rgb(12_26_58/0.12)] group-hover:bg-page"
							>
								<!-- Icons, each named by its action and the row, with the action as its tooltip. -->
								<div class="flex justify-end gap-0.5">
									{#if def.openAt}
										<a
											class="btn-ghost h-8"
											href={rowHref(row)}
											aria-label="{m.asg_open()} {labelOf(def, row)}"
										>
											{m.asg_open()}
										</a>
									{:else}
										<a
											class="btn-ghost size-8 px-0"
											href={rowHref(row)}
											title={m.view()}
											aria-label="{m.view()} {labelOf(def, row)}"
										>
											<Eye aria-hidden="true" class="size-4" />
										</a>
									{/if}
									{#if rowCan(def, row, 'change', permissions)}
										<a
											class="btn-ghost size-8 px-0"
											href="/{urlModel}/{row.id}/edit"
											title={m.edit()}
											aria-label="{m.edit()} {labelOf(def, row)}"
										>
											<Pencil aria-hidden="true" class="size-4" />
										</a>
									{/if}
									{#if rowCan(def, row, 'delete', permissions)}
										<button
											type="button"
											class="btn-ghost size-8 px-0 hover:bg-danger-bg hover:text-danger-text"
											title={m.action_delete()}
											aria-label="{m.action_delete()} {labelOf(def, row)}"
											onclick={() => {
												deleting = { id: row.id, name: labelOf(def, row) };
												deleteOpen = true;
											}}
										>
											<Trash2 aria-hidden="true" class="size-4" />
										</button>
									{/if}
								</div>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		<div class="flex items-center justify-end gap-3 border-t border-border px-4 py-3 text-sm text-text-muted">
			<label for="list-limit">{m.rows_per_page()}</label>
			<select
				id="list-limit"
				class="input h-8 w-20"
				value={String(limit)}
				onchange={(e) => navigate({ limit: e.currentTarget.value })}
			>
				{#each PAGE_SIZES as size (size)}
					<option value={String(size)}>{size}</option>
				{/each}
			</select>
			<span>{m.page_of({ from, to, count: rows.count })}</span>
			<button
				type="button"
				class="btn-secondary h-8"
				disabled={offset === 0}
				onclick={() => navigate({ offset: String(Math.max(0, offset - limit)) })}
			>
				{m.previous()}
			</button>
			<button
				type="button"
				class="btn-secondary h-8"
				disabled={offset + limit >= rows.count}
				onclick={() => navigate({ offset: String(offset + limit) })}
			>
				{m.next()}
			</button>
		</div>
	{/if}
</section>

{#if deleting}
	<DeleteConfirmModal
		bind:open={deleteOpen}
		endpoint={def.endpoint}
		id={deleting.id}
		name={deleting.name}
		confirmByName={def.confirmByName}
	/>
{/if}

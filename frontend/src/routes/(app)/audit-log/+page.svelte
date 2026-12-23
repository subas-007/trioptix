<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import { formatDate } from '#lib/utils/format.ts';
	import { auditAction, modelLabel } from '#lib/utils/modelNames.ts';

	let { data } = $props();
	const LIMIT = 50;
	const count = $derived(data.page?.count ?? 0);
	const from = $derived(count ? data.offset + 1 : 0);
	const to = $derived(Math.min(data.offset + (data.page?.results.length ?? 0), count));

	function changesText(changes: unknown): string {
		let parsed = changes;
		if (typeof changes === 'string') {
			try {
				parsed = JSON.parse(changes);
			} catch {
				return changes;
			}
		}
		if (!parsed || typeof parsed !== 'object') return m.none();
		return Object.keys(parsed).join(', ') || m.none();
	}

	function filter(key: 'actor' | 'model', value: string) {
		const url = new URL(page.url.href);
		if (value) url.searchParams.set(key, value);
		else url.searchParams.delete(key);
		url.searchParams.delete('offset');
		void goto(url, { reset: false });
	}

	function goOffset(offset: number) {
		const url = new URL(page.url.href);
		url.searchParams.set('offset', String(Math.max(0, offset)));
		void goto(url, { reset: false });
	}
</script>

<section aria-label={m.audit_log_title()} class="card">
	<!-- Filters (FR-PLT-02, UAT-PLT-02), written like the shared list toolbar. -->
	<div class="flex flex-wrap items-end gap-3 border-b border-border p-4">
		{#each [{ key: 'actor', label: m.f_user(), options: data.actors }, { key: 'model', label: m.audit_object(), options: data.models }] as const as f (f.key)}
			<div>
				<label class="sr-only" for="filter-{f.key}">{m.filter_by({ name: f.label })}</label>
				<select
					id="filter-{f.key}"
					class="input w-44"
					value={page.url.searchParams.get(f.key) ?? ''}
					onchange={(e) => filter(f.key, e.currentTarget.value)}
				>
					<option value="">{f.label}</option>
					{#each f.options as option (option.value)}
						<option value={option.value}>{option.label}</option>
					{/each}
				</select>
			</div>
		{/each}
	</div>
	{#if data.loadError}
		<div class="p-4">
			<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
		</div>
	{:else if !data.page || data.page.results.length === 0}
		<EmptyState
			title={m.empty_title({ name: m.audit_log_title().toLowerCase() })}
			body={page.url.searchParams.get('actor') || page.url.searchParams.get('model')
				? m.empty_filtered()
				: m.empty_cannot_add()}
		/>
	{:else}
		<div class="relative overflow-x-auto">
			<table class="w-full text-left text-sm">
				<thead class="border-b border-border bg-page text-text-muted">
					<tr>
						<th scope="col" class="h-10 px-4 font-medium">{m.audit_when()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.audit_actor()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.audit_action()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.audit_object()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.audit_changes()}</th>
					</tr>
				</thead>
				<tbody>
					{#each data.page.results as entry (entry.id)}
						<tr class="border-b border-border last:border-0">
							<td class="h-11 px-4 whitespace-nowrap text-text">{formatDate(entry.timestamp)}</td>
							<td class="h-11 px-4 text-text">{entry.actor?.str ?? m.audit_system()}</td>
							<td class="h-11 px-4 text-text">{auditAction(entry.action)}</td>
							<td class="h-11 px-4 text-text">
								<span class="text-text-muted">{modelLabel(entry.model) ?? entry.model}</span> · {entry.object_repr}
							</td>
							<td class="h-11 px-4 text-text-muted">{changesText(entry.changes)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		<div class="flex items-center justify-end gap-3 border-t border-border px-4 py-3 text-sm text-text-muted">
			<span>{m.page_of({ from, to, count })}</span>
			<button
				type="button"
				class="btn-secondary h-8"
				disabled={data.offset === 0}
				onclick={() => goOffset(data.offset - LIMIT)}
			>
				{m.previous()}
			</button>
			<button
				type="button"
				class="btn-secondary h-8"
				disabled={data.offset + LIMIT >= count}
				onclick={() => goOffset(data.offset + LIMIT)}
			>
				{m.next()}
			</button>
		</div>
	{/if}
</section>

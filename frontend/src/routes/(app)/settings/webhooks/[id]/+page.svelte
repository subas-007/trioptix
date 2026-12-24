<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { formatDate } from '#lib/utils/format.ts';

	let { data } = $props();
	const statusLabel = {
		pending: m.wh_status_pending(),
		delivered: m.wh_status_delivered(),
		failed: m.wh_status_failed()
	};
</script>

<section class="card max-w-5xl">
	<div class="border-b border-border px-4 py-3">
		<h2 class="text-base font-semibold text-text">{m.wh_deliveries()}</h2>
		{#if data.hook}<p class="mt-0.5 truncate text-sm text-text-muted">{data.hook.url}</p>{/if}
	</div>
	{#if data.loadError}
		<div class="p-4">
			<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
		</div>
	{:else if data.deliveries.length === 0}
		<EmptyState title={m.wh_deliveries_empty()} body={m.wh_hint()} />
	{:else}
		<div class="relative overflow-x-auto">
			<table class="w-full text-left text-sm">
				<thead class="border-b border-border bg-page text-text-muted">
					<tr>
						<th scope="col" class="h-10 px-4 font-medium">{m.wh_event()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.f_status()}</th>
						<th scope="col" class="h-10 px-4 text-right font-medium">{m.wh_attempts()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.wh_response()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.wh_sent()}</th>
					</tr>
				</thead>
				<tbody>
					{#each data.deliveries as d (d.id)}
						<tr class="border-b border-border last:border-0">
							<td class="h-11 px-4 font-mono text-xs text-text">{d.event}</td>
							<td class="h-11 px-4"><StatusBadge value={d.status} label={statusLabel[d.status]} /></td>
							<td class="h-11 px-4 text-right text-text">{d.attempts}</td>
							<td class="h-11 px-4 text-text">{d.response_status ?? '—'}{d.error ? ` · ${d.error}` : ''}</td>
							<td class="h-11 px-4 text-text">{formatDate(d.delivered_at ?? d.created_at)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
</section>

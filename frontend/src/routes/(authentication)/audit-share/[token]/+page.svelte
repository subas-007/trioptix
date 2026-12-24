<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import ResultBadge from '#lib/components/ResultBadge.svelte';
	import { formatBytes, formatDate } from '#lib/utils/format.ts';

	/** R3-2: what the audit page shows for one audit, read-only, for an external auditor. */
	let { data } = $props();
	const share = $derived(data.share);
	const resultLabel: Record<string, () => string> = {
		compliant: () => m.qr_res_compliant(),
		partially_compliant: () => m.qr_res_partial(),
		non_compliant: () => m.qr_res_non_compliant(),
		not_applicable: () => m.qr_res_not_applicable(),
		not_assessed: () => m.qr_res_not_assessed()
	};
	const RESULTS = ['compliant', 'partially_compliant', 'non_compliant', 'not_applicable', 'not_assessed'];
	const pct = (v: number | null) => (v === null ? '—' : `${v}%`);
</script>

<svelte:head><title>{data.title} · {m.product_name()}</title></svelte:head>

{#if !share}
	<h2 class="text-xl font-semibold text-text">{m.link_invalid()}</h2>
	<p class="mt-1 text-sm text-text-muted">{m.ap_link_invalid_body()}</p>
{:else}
	<h2 class="text-xl font-semibold text-text">{share.audit.name}</h2>
	<p class="mt-1 text-sm text-text-muted">
		{share.audit.framework} · {m.ap_shared({
			who: share.shared_by || '—',
			date: formatDate(share.expires_at)
		})}
	</p>
	{#if share.note}
		<p
			class="mt-3 rounded-md border border-border bg-page p-3 text-sm break-words whitespace-pre-line text-text"
		>
			{share.note}
		</p>
	{/if}

	<section aria-labelledby="ap-summary" class="mt-6">
		<h3 id="ap-summary" class="text-base font-semibold text-text">{m.ap_summary()}</h3>
		<dl class="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
			<div class="rounded-md border border-border p-3">
				<dt class="text-text-muted">{m.ap_in_scope()}</dt>
				<dd class="text-lg font-semibold text-text">{share.metrics.assessable_count}</dd>
			</div>
			<div class="rounded-md border border-border p-3">
				<dt class="text-text-muted">{m.ap_progress()}</dt>
				<dd class="text-lg font-semibold text-text">{share.metrics.progress}%</dd>
			</div>
			<div class="rounded-md border border-border p-3">
				<dt class="text-text-muted">{m.ap_compliance()}</dt>
				<dd class="text-lg font-semibold text-text">{pct(share.metrics.compliance_percentage)}</dd>
			</div>
			<div class="rounded-md border border-border p-3">
				<dt class="text-text-muted">{m.metric_score()}</dt>
				<dd class="text-lg font-semibold text-text">{share.metrics.score ?? '—'}</dd>
			</div>
		</dl>
		<ul class="mt-3 flex flex-wrap gap-2 text-sm">
			{#each RESULTS as r (r)}
				<li><ResultBadge result={r} label="{resultLabel[r]?.() ?? r}: {share.metrics.results[r] ?? 0}" /></li>
			{/each}
		</ul>
	</section>

	{#if share.sections.length}
		<section aria-labelledby="ap-sections" class="mt-6">
			<h3 id="ap-sections" class="text-base font-semibold text-text">{m.ap_sections()}</h3>
			<div class="mt-3 overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border text-text-muted">
						<tr>
							<th scope="col" class="h-9 pr-4 font-medium">{m.ap_section()}</th>
							<th scope="col" class="h-9 pr-4 font-medium">{m.ap_in_scope()}</th>
							<th scope="col" class="h-9 font-medium">{m.ap_compliance()}</th>
						</tr>
					</thead>
					<tbody>
						{#each share.sections as s (s.section)}
							<tr class="border-b border-border last:border-0">
								<td class="py-2 pr-4 text-text">{s.section}</td>
								<td class="py-2 pr-4 text-text">{s.total}</td>
								<td class="py-2 text-text">{pct(s.compliance_percentage)}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</section>
	{/if}

	<section aria-labelledby="ap-requirements" class="mt-6">
		<h3 id="ap-requirements" class="text-base font-semibold text-text">{m.ap_requirements()}</h3>
		<ol class="mt-3 flex flex-col divide-y divide-border">
			{#each share.requirements as r, i (i)}
				<li class="flex flex-col gap-2 py-3">
					<div class="flex flex-wrap items-start justify-between gap-2">
						<p class="text-sm font-medium text-text">{[r.ref_id, r.name].filter(Boolean).join(' ')}</p>
						<ResultBadge result={r.result} label={resultLabel[r.result]?.() ?? r.result} />
					</div>
					{#if r.observation}
						<p class="text-sm break-words whitespace-pre-line text-text">{r.observation}</p>
					{/if}
					{#if r.answers}
						<p class="text-xs break-words whitespace-pre-line text-text-muted">{r.answers}</p>
					{/if}
					{#if r.applied_controls.length}
						<p class="text-xs text-text-muted">{m.ap_controls()}: {r.applied_controls.join(', ')}</p>
					{/if}
					{#if r.evidences.length}
						<ul class="flex flex-col gap-1 text-xs">
							{#each r.evidences as e, j (j)}
								<li class="flex flex-wrap items-center gap-2 text-text-muted">
									<span>{m.ap_evidence()}: {e.name}</span>
									{#if e.file}
										<form method="POST" action="/audit-share/{data.token}/file">
											<input type="hidden" name="file" value={e.file.id} />
											<button type="submit" class="link">
												{m.ap_download({ name: e.file.filename, size: formatBytes(e.file.size) })}
											</button>
										</form>
									{/if}
								</li>
							{/each}
						</ul>
					{/if}
				</li>
			{/each}
		</ol>
	</section>
{/if}

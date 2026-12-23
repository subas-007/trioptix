<script lang="ts">
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import CircleX from '@lucide/svelte/icons/circle-x';
	import Info from '@lucide/svelte/icons/info';
	import TriangleAlert from '@lucide/svelte/icons/triangle-exclamation-point';
	import { m } from '#lib/paraglide/messages.js';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import type { Diagnostic, TestReport } from '#lib/utils/integrations.ts';
	import JsonViewer from './JsonViewer.svelte';

	/** What one dry run found: status and timing, the diagnostics in plain words, then the raw exchange. */
	let { report }: { report: TestReport } = $props();

	type Tab = 'body' | 'request' | 'response';
	let tab = $state<Tab>('body');
	const uid = $props.id();
	const TABS: { id: Tab; label: () => string }[] = [
		{ id: 'body', label: () => m.ih_tab_body() },
		{ id: 'request', label: () => m.ih_tab_request() },
		{ id: 'response', label: () => m.ih_tab_response() }
	];
	const ICON = { error: CircleX, warning: TriangleAlert, info: Info, ok: CircleCheck };
	const LEVEL = {
		error: () => m.ih_level_error(),
		warning: () => m.ih_level_warning(),
		info: () => m.ih_level_info(),
		ok: () => m.ih_level_ok()
	};
	const TONE: Record<Diagnostic['level'], string> = {
		error: 'text-danger-text',
		warning: 'text-text',
		info: 'text-text-muted',
		ok: 'text-primary'
	};
	// Problems first, then what went well, then notes.
	const ORDER = { error: 0, warning: 1, ok: 2, info: 3 };
	const sorted = $derived([...report.diagnostics].sort((a, b) => ORDER[a.level] - ORDER[b.level]));
	const headerRows = $derived(
		Object.entries(tab === 'request' ? (report.request.headers ?? {}) : report.response_headers)
	);

	function onTabKey(e: KeyboardEvent, index: number) {
		const by = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
		if (!by) return;
		e.preventDefault();
		const next = TABS[(index + by + TABS.length) % TABS.length]!;
		tab = next.id;
		document.getElementById(`ts-tab-${next.id}-${uid}`)?.focus();
	}
</script>

<div class="flex flex-col gap-4" data-testid="troubleshooter-report">
	<dl class="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
		<div class="flex items-center gap-2">
			<dt class="text-text-muted">{m.ih_result()}</dt>
			<dd>
				<StatusBadge
					value={report.ok ? 'ok' : 'failing'}
					label={report.ok ? m.ih_status_ok() : m.ih_status_failing()}
				/>
			</dd>
		</div>
		<div class="flex items-center gap-2">
			<dt class="text-text-muted">{m.ih_http_status()}</dt>
			<dd class="font-mono font-medium text-text" data-testid="ts-status">{report.status ?? '—'}</dd>
		</div>
		<div class="flex items-center gap-2">
			<dt class="text-text-muted">{m.ih_latency()}</dt>
			<dd class="font-mono font-medium text-text">
				{report.latency_ms === null ? '—' : m.ih_ms({ ms: report.latency_ms })}
			</dd>
		</div>
		{#if report.records !== null}
			<div class="flex items-center gap-2">
				<dt class="text-text-muted">{m.ih_records()}</dt>
				<dd class="font-mono font-medium text-text">{report.records}</dd>
			</div>
		{/if}
	</dl>

	<section aria-labelledby="ts-diag-{uid}">
		<h3 id="ts-diag-{uid}" class="mb-2 text-sm font-semibold text-text">{m.ih_diagnostics()}</h3>
		<ul class="flex flex-col gap-2">
			{#each sorted as d, i (i)}
				{const Icon = $derived(ICON[d.level])}
				<li
					class="flex items-start gap-2 rounded-md border border-border px-3 py-2 text-sm"
					data-code={d.code}
				>
					<Icon aria-hidden="true" class="mt-0.5 size-4 shrink-0 {TONE[d.level]}" />
					<p class="text-text">
						<span class="font-medium {TONE[d.level]}">{LEVEL[d.level]()}:</span>
						{d.message}
					</p>
				</li>
			{/each}
		</ul>
	</section>

	<section>
		<div role="tablist" aria-label={m.ih_exchange()} class="mb-3 flex gap-1 border-b border-border">
			{#each TABS as t, i (t.id)}
				<button
					type="button"
					role="tab"
					id="ts-tab-{t.id}-{uid}"
					aria-selected={tab === t.id}
					aria-controls="ts-panel-{uid}"
					tabindex={tab === t.id ? 0 : -1}
					class={[
						'-mb-px border-b-2 px-3 py-2 text-sm font-medium',
						tab === t.id
							? 'border-primary text-primary'
							: 'border-transparent text-text-muted hover:text-text'
					]}
					onclick={() => (tab = t.id)}
					onkeydown={(e) => onTabKey(e, i)}
				>
					{t.label()}
				</button>
			{/each}
		</div>
		<div id="ts-panel-{uid}" role="tabpanel" aria-labelledby="ts-tab-{tab}-{uid}">
			{#if tab === 'body'}
				<JsonViewer body={report.body} isJson={report.is_json} truncated={report.body_truncated} />
			{:else}
				{#if tab === 'request' && report.request.url}
					<p class="mb-2 font-mono text-xs break-all text-text">
						<span class="font-semibold">{report.request.method}</span>
						{report.request.url}
					</p>
				{/if}
				{#if headerRows.length}
					<table class="w-full text-left font-mono text-xs">
						<thead class="sr-only">
							<tr><th>{m.ih_header_name()}</th><th>{m.ih_header_value()}</th></tr>
						</thead>
						<tbody class="divide-y divide-border">
							{#each headerRows as [name, value] (name)}
								<tr>
									<th scope="row" class="py-1.5 pr-4 align-top font-medium whitespace-nowrap text-text">
										{name}
									</th>
									<td class="py-1.5 break-all text-text-muted">{value}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				{:else}
					<p class="text-sm text-text-muted">{m.ih_no_headers()}</p>
				{/if}
			{/if}
		</div>
	</section>
</div>

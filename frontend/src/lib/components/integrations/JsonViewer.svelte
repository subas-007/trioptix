<script lang="ts">
	import Search from '@lucide/svelte/icons/search';
	import { m } from '#lib/paraglide/messages.js';
	import { bodyLines, highlight } from '#lib/utils/integrations.ts';

	/** The raw answer, formatted, with search: matches are marked and can be shown alone. */
	let { body, isJson, truncated = false }: { body: string; isJson: boolean; truncated?: boolean } = $props();

	const MAX_LINES = 4000;
	const uid = $props.id();
	let query = $state('');
	let onlyMatches = $state(false);
	const lines = $derived(bodyLines(body, isJson));
	const q = $derived(query.trim());
	const numbered = $derived(lines.map((text, i) => ({ n: i + 1, text })));
	const matches = $derived(q ? numbered.filter((l) => l.text.toLowerCase().includes(q.toLowerCase())) : []);
	const shown = $derived((q && onlyMatches ? matches : numbered).slice(0, MAX_LINES));
</script>

<div class="flex flex-col gap-2">
	<div class="flex flex-wrap items-center gap-3">
		<div class="relative min-w-56 flex-1">
			<Search
				aria-hidden="true"
				class="pointer-events-none absolute top-2.5 left-2.5 size-4 text-text-muted"
			/>
			<label class="sr-only" for="jv-search-{uid}">{m.ih_search_body()}</label>
			<input
				id="jv-search-{uid}"
				type="search"
				class="input pl-8"
				placeholder={m.ih_search_body()}
				bind:value={query}
			/>
		</div>
		<label class="inline-flex items-center gap-2 text-sm text-text">
			<input type="checkbox" class="size-4 accent-primary" bind:checked={onlyMatches} disabled={!q} />
			{m.ih_only_matches()}
		</label>
		<p class="text-sm text-text-muted" role="status">
			{q ? m.ih_matches({ count: matches.length }) : m.ih_lines({ count: lines.length })}
		</p>
	</div>
	{#if lines.length}
		<!-- svelte-ignore a11y_no_noninteractive_tabindex (a scrollable region must take focus to scroll by keyboard) -->
		<pre
			class="max-h-96 overflow-auto rounded-md border border-border bg-page p-2 font-mono text-xs leading-5 text-text"
			tabindex="0"
			aria-label={m.ih_body()}><code
				>{#each shown as line (line.n)}<span class="block whitespace-pre"
						><span class="mr-3 inline-block w-10 text-right text-text-muted select-none" aria-hidden="true"
							>{line.n}</span
						>{#each highlight(line.text, q) as part, i (i)}{#if part.hit}<mark
									class="rounded-sm bg-primary-subtle text-text ring-1 ring-primary">{part.text}</mark
								>{:else}{part.text}{/if}{/each}</span
					>{/each}</code
			></pre>
	{:else}
		<p class="text-sm text-text-muted">{m.ih_empty_body()}</p>
	{/if}
	{#if truncated || lines.length > MAX_LINES}
		<p class="hint">{m.ih_body_truncated()}</p>
	{/if}
</div>

<script lang="ts">
	import type { FieldGuide } from '#lib/utils/fieldHelp.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Choice } from '#lib/types.ts';
	import FieldShell from './FieldShell.svelte';

	/**
	 * Single or multiple choice with async search through the BFF proxy (Spec §11.2), or over a fixed
	 * list. ARIA 1.2 combobox: the input owns a listbox; arrows move, Enter picks, Esc closes.
	 */
	let {
		name,
		label,
		value = $bindable(),
		multiple = false,
		endpoint,
		toOption,
		options: fixed,
		refs = {},
		errors,
		hint,
		guide,
		required = false,
		onpick
	}: {
		name: string;
		label: string;
		value?: unknown;
		multiple?: boolean;
		/** e.g. `/fe-api/folders/` — searched with `?search=&limit=20`. */
		endpoint?: string;
		toOption?: (obj: Record<string, unknown>) => Choice;
		options?: Choice[];
		/** Labels for the values already chosen: `{id: label}`. */
		refs?: Record<string, string>;
		errors?: string[] | null;
		hint?: string;
		/** Field Help (release 2): the expected type, format and checks. */
		guide?: FieldGuide;
		required?: boolean;
		/** Called with the chosen row as the API returned it (an endpoint search only). */
		onpick?: (row: Record<string, unknown>) => void;
	} = $props();

	// Unique per instance: a dialog field never shares an id with the page form behind it (D-17).
	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
	const listId = $derived(`${id}-list`);
	let query = $state('');
	let open = $state(false);
	let active = $state(-1);
	let found = $state<Choice[]>([]);
	let loading = $state(false);
	let failed = $state(false);
	let known = $state<Record<string, string>>({});
	// The rows behind the options found, for onpick (not reactive: read once, on pick).
	const rowsByValue: Record<string, Record<string, unknown>> = {};
	let timer: ReturnType<typeof setTimeout> | undefined;

	const selected = $derived<string[]>(
		multiple ? (Array.isArray(value) ? value.map(String) : []) : value ? [String(value)] : []
	);
	const labelFor = (v: string) => known[v] ?? refs[v] ?? fixed?.find((o) => o.value === v)?.label ?? v;
	const shown = $derived(found.filter((o) => !multiple || !selected.includes(o.value)));

	async function search(q: string) {
		if (fixed) {
			const needle = q.toLowerCase();
			found = fixed
				.filter((o) => o.label.toLowerCase().includes(needle) || o.value.toLowerCase().includes(needle))
				.slice(0, 50);
			return;
		}
		if (!endpoint) return;
		loading = true;
		failed = false;
		try {
			const url = `${endpoint}${endpoint.includes('?') ? '&' : '?'}limit=20&search=${encodeURIComponent(q)}`;
			const res = await fetch(url, { headers: { Accept: 'application/json' } });
			if (!res.ok) {
				found = [];
				failed = true;
				return;
			}
			const body = (await res.json()) as { results?: Record<string, unknown>[] } | Record<string, unknown>[];
			const rows = Array.isArray(body) ? body : (body.results ?? []);
			found = rows.map((r) => {
				const option = toOption ? toOption(r) : { value: String(r.id), label: String(r.name ?? r.id) };
				rowsByValue[option.value] = r;
				return option;
			});
			for (const o of found) known[o.value] = o.label;
		} catch {
			found = [];
			failed = true;
		} finally {
			loading = false;
		}
	}

	function onInput() {
		open = true;
		active = -1;
		clearTimeout(timer);
		timer = setTimeout(() => search(query), 300);
	}

	function openList() {
		if (!open) {
			open = true;
			void search(query);
		}
	}

	function pick(option: Choice) {
		known[option.value] = option.label;
		if (multiple) value = [...selected, option.value];
		else {
			value = option.value;
			open = false;
		}
		query = '';
		active = -1;
		const row = rowsByValue[option.value];
		if (onpick && row) onpick(row);
	}

	function unpick(v: string) {
		value = multiple ? selected.filter((s) => s !== v) : '';
	}

	function onKeydown(event: KeyboardEvent) {
		if (event.key === 'ArrowDown') {
			event.preventDefault();
			openList();
			active = Math.min(active + 1, shown.length - 1);
		} else if (event.key === 'ArrowUp') {
			event.preventDefault();
			active = Math.max(active - 1, 0);
		} else if (event.key === 'Enter' && open && shown[active]) {
			event.preventDefault();
			pick(shown[active] as Choice);
		} else if (event.key === 'Escape' && open) {
			event.preventDefault();
			event.stopPropagation();
			open = false;
		} else if (event.key === 'Backspace' && !query && multiple && selected.length) {
			unpick(selected[selected.length - 1] as string);
		}
	}
</script>

<FieldShell {id} {label} {required} {hint} {errors} {guide}>
	{#snippet children({ describedBy, invalid })}
		<div class="relative">
			<div
				class={[
					'flex min-h-9 flex-wrap items-center gap-1 rounded-md border bg-surface px-2 py-1 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-primary',
					invalid ? 'border-danger' : 'border-border-input'
				]}
			>
				{#each selected as v (v)}
					<span
						class="inline-flex h-7 items-center gap-1 rounded-sm bg-primary-subtle px-2 text-sm text-primary-hover"
					>
						{labelFor(v)}
						<button
							type="button"
							class="inline-flex size-6 cursor-pointer items-center justify-center rounded-sm hover:bg-surface"
							aria-label="{m.remove()} {labelFor(v)}"
							onclick={() => unpick(v)}
						>
							×
						</button>
					</span>
				{/each}
				<input
					{id}
					type="text"
					role="combobox"
					autocomplete="off"
					class="h-7 min-w-24 flex-1 bg-transparent px-1 text-sm text-text outline-none placeholder:text-text-muted"
					placeholder={m.search()}
					aria-expanded={open}
					aria-controls={listId}
					aria-autocomplete="list"
					aria-required={required || undefined}
					aria-invalid={invalid || undefined}
					aria-describedby={describedBy}
					aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
					bind:value={query}
					oninput={onInput}
					onfocus={openList}
					onclick={openList}
					onkeydown={onKeydown}
					onblur={() => setTimeout(() => (open = false), 150)}
				/>
			</div>
			{#if open}
				<ul
					id={listId}
					role="listbox"
					aria-label={label}
					aria-multiselectable={multiple || undefined}
					class="absolute z-40 mt-1 max-h-60 w-full overflow-auto rounded-md border border-border bg-surface py-1 text-sm shadow-raised"
				>
					{#if loading}
						<li class="px-3 py-2 text-text-muted" role="presentation">{m.loading()}</li>
					{:else if failed}
						<li class="px-3 py-2 text-danger-text" role="presentation">{m.search_failed()}</li>
					{:else if shown.length === 0}
						<li class="px-3 py-2 text-text-muted" role="presentation">{m.no_results()}</li>
					{:else}
						{#each shown as option, i (option.value)}
							<li
								id="{listId}-{i}"
								role="option"
								aria-selected={selected.includes(option.value)}
								class={[
									'cursor-pointer px-3 py-2 text-text',
									i === active ? 'bg-primary-subtle text-primary-hover' : 'hover:bg-page'
								]}
								onmousedown={(e) => {
									e.preventDefault();
									pick(option);
								}}
							>
								{option.label}
							</li>
						{/each}
					{/if}
				</ul>
			{/if}
		</div>
		{#if multiple}
			{#each selected as v (v)}<input type="hidden" {name} value={v} />{/each}
		{:else}
			<input type="hidden" {name} value={selected[0] ?? ''} />
		{/if}
	{/snippet}
</FieldShell>

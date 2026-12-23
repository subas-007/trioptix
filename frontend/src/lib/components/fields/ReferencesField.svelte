<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';

	type Reference = { ref_id: string; reference_link: string; is_cve: boolean; is_kev: boolean };

	/**
	 * A vulnerability's references (CVE ids, advisories) as rows; the list travels as JSON in one
	 * hidden input, because the form is sent as FormData.
	 */
	let {
		name,
		label,
		value = $bindable('[]'),
		errors,
		hint
	}: { name: string; label: string; value?: string; errors?: string[] | null; hint?: string } = $props();

	// Unique per instance: a dialog field never shares an id with the page form behind it (D-17).
	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
	const invalid = $derived(Boolean(errors?.length));

	function parse(raw: string): Reference[] {
		try {
			const list: unknown = JSON.parse(raw || '[]');
			if (!Array.isArray(list)) return [];
			return list.map((r: Partial<Reference>) => ({
				ref_id: String(r.ref_id ?? ''),
				reference_link: String(r.reference_link ?? ''),
				is_cve: Boolean(r.is_cve),
				is_kev: Boolean(r.is_kev)
			}));
		} catch {
			return [];
		}
	}

	let rows = $state<Reference[]>(parse(value));

	function sync() {
		value = JSON.stringify(rows.filter((r) => r.ref_id.trim() || r.reference_link.trim()));
	}

	function add() {
		rows.push({ ref_id: '', reference_link: '', is_cve: false, is_kev: false });
	}

	function remove(index: number) {
		rows.splice(index, 1);
		sync();
	}
</script>

<fieldset
	aria-describedby={[hint ? `${id}-hint` : '', invalid ? `${id}-error` : ''].filter(Boolean).join(' ') ||
		undefined}
>
	<legend class="label">{label}</legend>
	<input type="hidden" {name} {value} />
	{#if rows.length}
		<ul class="flex flex-col gap-2">
			{#each rows as row, index (index)}
				<li class="flex flex-wrap items-center gap-2 rounded-md border border-border p-2">
					<input
						class="input w-44 flex-none"
						aria-label={m.ref_identifier({ n: index + 1 })}
						placeholder="CVE-2026-12345"
						maxlength={100}
						bind:value={row.ref_id}
						oninput={sync}
						aria-invalid={invalid || undefined}
					/>
					<input
						class="input min-w-48 flex-1"
						aria-label={m.ref_link({ n: index + 1 })}
						placeholder="https://"
						maxlength={2048}
						bind:value={row.reference_link}
						oninput={sync}
						aria-invalid={invalid || undefined}
					/>
					<label class="flex items-center gap-2 text-sm font-medium text-text">
						<input
							type="checkbox"
							class="size-4 rounded-sm border-border-input accent-primary"
							bind:checked={row.is_cve}
							onchange={sync}
						/>
						{m.ref_is_cve()}<span class="sr-only"> {index + 1}</span>
					</label>
					<label class="flex items-center gap-2 text-sm font-medium text-text">
						<input
							type="checkbox"
							class="size-4 rounded-sm border-border-input accent-primary"
							bind:checked={row.is_kev}
							onchange={sync}
						/>
						{m.ref_is_kev()}<span class="sr-only"> {index + 1}</span>
					</label>
					<button
						type="button"
						class="btn-ghost"
						aria-label={m.ref_remove({ n: index + 1 })}
						onclick={() => remove(index)}
					>
						{m.remove()}
					</button>
				</li>
			{/each}
		</ul>
	{/if}
	<button type="button" class="btn-secondary mt-2" onclick={add}>{m.ref_add()}</button>
	{#if hint}<p id="{id}-hint" class="hint">{hint}</p>{/if}
	{#if invalid}<p id="{id}-error" class="field-error">{errors?.join(' ')}</p>{/if}
</fieldset>

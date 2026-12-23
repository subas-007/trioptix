<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import type { Choice } from '#lib/types.ts';

	type Ref = { kind: string; reference: string; valid_until: string | null };

	/**
	 * The evidence a vendor review relied on (SOC 2, ISO 27001, pentest, NDA, DPA…) as rows; the list
	 * travels as JSON in one hidden input, like ReferencesField, because the form is sent as FormData.
	 */
	let {
		name,
		label,
		value = $bindable('[]'),
		options,
		errors,
		hint
	}: {
		name: string;
		label: string;
		value?: string;
		options: Choice[];
		errors?: string[] | null;
		hint?: string;
	} = $props();

	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
	const invalid = $derived(Boolean(errors?.length));

	function parse(raw: string): Ref[] {
		try {
			const list: unknown = JSON.parse(raw || '[]');
			if (!Array.isArray(list)) return [];
			return list.map((r: Partial<Ref>) => ({
				kind: String(r.kind ?? 'other'),
				reference: String(r.reference ?? ''),
				valid_until: r.valid_until ? String(r.valid_until) : null
			}));
		} catch {
			return [];
		}
	}

	let rows = $state<Ref[]>(parse(value));

	function sync() {
		value = JSON.stringify(
			rows
				.filter((r) => r.reference.trim() || r.valid_until)
				.map((r) => ({ ...r, valid_until: r.valid_until || null }))
		);
	}

	function add() {
		rows.push({ kind: options[0]?.value ?? 'other', reference: '', valid_until: null });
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
					<select
						class="input w-56 flex-none"
						aria-label={m.vr_evidence_kind({ n: index + 1 })}
						bind:value={row.kind}
						onchange={sync}
					>
						{#each options as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
					</select>
					<input
						class="input min-w-48 flex-1"
						aria-label={m.vr_evidence_reference({ n: index + 1 })}
						placeholder={m.vr_evidence_placeholder()}
						maxlength={300}
						bind:value={row.reference}
						oninput={sync}
						aria-invalid={invalid || undefined}
					/>
					<input
						type="date"
						class="input w-44 flex-none"
						aria-label={m.vr_evidence_valid_until({ n: index + 1 })}
						value={row.valid_until ?? ''}
						oninput={(e) => {
							row.valid_until = e.currentTarget.value || null;
							sync();
						}}
					/>
					<button
						type="button"
						class="btn-ghost"
						aria-label={m.vr_evidence_remove({ n: index + 1 })}
						onclick={() => remove(index)}
					>
						{m.remove()}
					</button>
				</li>
			{/each}
		</ul>
	{/if}
	<button type="button" class="btn-secondary mt-2" onclick={add}>{m.vr_evidence_add()}</button>
	{#if hint}<p id="{id}-hint" class="hint">{hint}</p>{/if}
	{#if invalid}<p id="{id}-error" class="field-error">{errors?.join(' ')}</p>{/if}
</fieldset>

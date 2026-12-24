<script lang="ts">
	import Plus from '@lucide/svelte/icons/plus';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { m } from '#lib/paraglide/messages.js';
	import { hasPattern, ruleUnit, type Row } from '#lib/utils/customizer.ts';
	import { FIELD_TYPES, idFromLabel, type FieldType } from '#lib/utils/formSchema.ts';
	import { typeLabel } from '#lib/utils/fieldHelp.ts';
	import Checkbox from './fields/Checkbox.svelte';
	import NumberField from './fields/NumberField.svelte';
	import Select from './fields/Select.svelte';
	import TextArea from './fields/TextArea.svelte';
	import TextField from './fields/TextField.svelte';

	/**
	 * One field of the Form customizer (release 2, request 2), edited in an inline drawer. Apply keeps
	 * the change in the page's working copy; the page's Save changes sends them all at once.
	 */
	let {
		row,
		taken,
		onapply,
		oncancel
	}: {
		row: Row;
		/** Ids already in use in this form (a new field's id must differ). */
		taken: string[];
		onapply: (row: Row) => void;
		oncancel: () => void;
	} = $props();

	// A working copy: Cancel leaves the page's row untouched.
	// svelte-ignore state_referenced_locally
	let draft = $state<Row>(structuredClone($state.snapshot(row)) as Row);
	let idTouched = $state(false);
	let errors = $state<Record<string, string[]>>({});

	const typeOptions = FIELD_TYPES.map((t) => ({ value: t, label: typeLabel(t) }));
	const unit = $derived(ruleUnit(draft.type));
	const choiceType = $derived(draft.type === 'select' || draft.type === 'multi-select');

	function onLabel(value: string) {
		draft.label = value;
		if (draft.isNew && !idTouched) draft.fieldId = idFromLabel(value);
	}

	function check(): boolean {
		const e: Record<string, string[]> = {};
		if (!draft.builtin && !draft.label.trim()) e.label = [m.required()];
		if (draft.isNew) {
			if (!/^[a-z][a-z0-9_]{1,48}$/.test(draft.fieldId)) e.fieldId = [m.fc_id_format()];
			else if (taken.includes(draft.fieldId)) e.fieldId = [m.fc_id_taken()];
		}
		if (choiceType && !draft.options.some((o) => o.value.trim())) e.options = [m.fc_options_needed()];
		const values = draft.options.map((o) => o.value.trim()).filter(Boolean);
		if (new Set(values).size !== values.length) e.options = [m.fc_options_unique()];
		if (draft.rule.regex) {
			try {
				new RegExp(draft.rule.regex);
			} catch {
				e.regex = [m.fc_bad_pattern()];
			}
		}
		if (
			typeof draft.rule.min === 'number' &&
			typeof draft.rule.max === 'number' &&
			draft.rule.min > draft.rule.max
		)
			e.max = [m.fc_min_over_max()];
		errors = e;
		return Object.keys(e).length === 0;
	}

	function apply(event: SubmitEvent) {
		event.preventDefault();
		if (!check()) return;
		if (!choiceType) draft.options = [];
		if (!unit) {
			draft.rule.min = undefined;
			draft.rule.max = undefined;
		}
		if (!hasPattern(draft.type)) draft.rule.regex = undefined;
		onapply($state.snapshot(draft) as Row);
	}

	const minLabel = $derived(
		unit === 'length' ? m.fc_min_length() : unit === 'count' ? m.fc_min_count() : m.fc_min_value()
	);
	const maxLabel = $derived(
		unit === 'length' ? m.fc_max_length() : unit === 'count' ? m.fc_max_count() : m.fc_max_value()
	);
</script>

<form class="grid grid-cols-1 gap-4 sm:grid-cols-2" novalidate onsubmit={apply}>
	<TextField
		name="fc-label"
		label={draft.builtin ? m.fc_label_override() : m.fc_label()}
		required={!draft.builtin}
		value={draft.label}
		oninput={(e) => onLabel(e.currentTarget.value)}
		placeholder={draft.builtin ? draft.baseLabel : ''}
		maxlength={100}
		errors={errors.label}
	/>
	{#if draft.isNew}
		<TextField
			name="fc-id"
			label={m.fc_field_id()}
			required
			value={draft.fieldId}
			oninput={(e) => {
				idTouched = true;
				draft.fieldId = e.currentTarget.value;
			}}
			hint={m.fc_field_id_hint()}
			maxlength={49}
			errors={errors.fieldId}
		/>
		<Select
			name="fc-type"
			label={m.fc_type()}
			required
			bind:value={draft.type as FieldType}
			options={typeOptions}
			hint={m.fc_type_hint()}
		/>
	{:else}
		<div>
			<p class="label">{m.fc_type()}</p>
			<p class="text-sm text-text">
				{draft.type === 'link' ? m.fc_type_link() : typeLabel(draft.type)}
				<span class="text-text-muted">· {draft.builtin ? m.fc_builtin() : m.fc_type_locked()}</span>
			</p>
			<p class="hint font-mono">{draft.fieldId}</p>
		</div>
	{/if}
	<div class="flex items-end">
		{#if draft.platformRequired}
			<p class="text-sm text-text-muted">{m.fc_platform_required()}</p>
		{:else}
			<Checkbox name="fc-required" label={m.fc_required()} bind:checked={draft.required} />
		{/if}
	</div>
	<TextField
		name="fc-placeholder"
		label={m.fc_placeholder()}
		bind:value={draft.placeholder}
		maxlength={200}
		hint={m.fc_placeholder_hint()}
	/>
	<div class="sm:col-span-2">
		<TextArea
			name="fc-help"
			label={m.fc_help_text()}
			bind:value={draft.helpText}
			hint={draft.baseHint ? m.fc_help_default({ hint: draft.baseHint }) : m.fc_help_hint()}
			maxlength={500}
		/>
	</div>

	{#if choiceType}
		<fieldset class="flex flex-col gap-2 sm:col-span-2">
			<legend class="label">{m.fc_options()}</legend>
			{#each draft.options as option, i (i)}
				<div class="flex items-end gap-2">
					<div class="flex-1">
						<TextField
							name="fc-opt-label-{i}"
							label={m.fc_option_label()}
							value={option.label}
							oninput={(e) => {
								const text = e.currentTarget.value;
								const auto = !option.value || option.value === idFromLabel(option.label);
								option.label = text;
								if (auto) option.value = idFromLabel(text);
							}}
						/>
					</div>
					<div class="w-40">
						<TextField name="fc-opt-value-{i}" label={m.fc_option_value()} bind:value={option.value} />
					</div>
					<button
						type="button"
						class="btn-ghost h-9"
						aria-label={m.fc_option_remove({ label: option.label || String(i + 1) })}
						onclick={() => draft.options.splice(i, 1)}
					>
						<Trash2 aria-hidden="true" class="size-4" />
					</button>
				</div>
			{/each}
			<div>
				<button
					type="button"
					class="btn-secondary"
					onclick={() => draft.options.push({ value: '', label: '' })}
				>
					<Plus aria-hidden="true" class="size-4" />
					{m.fc_option_add()}
				</button>
			</div>
			{#if errors.options}<p class="field-error">{errors.options.join(' ')}</p>{/if}
		</fieldset>
	{/if}

	{#if unit || hasPattern(draft.type)}
		<fieldset class="grid grid-cols-1 gap-4 sm:col-span-2 sm:grid-cols-2">
			<legend class="label">{m.fc_validation()}</legend>
			{#if hasPattern(draft.type)}
				<div class="sm:col-span-2">
					<TextField
						name="fc-regex"
						label={m.fc_pattern()}
						bind:value={draft.rule.regex}
						hint={m.fc_pattern_hint()}
						maxlength={200}
						class="input font-mono"
						errors={errors.regex}
					/>
				</div>
			{/if}
			{#if unit}
				<NumberField name="fc-min" label={minLabel} bind:value={draft.rule.min} step="any" />
				<NumberField
					name="fc-max"
					label={maxLabel}
					bind:value={draft.rule.max}
					step="any"
					errors={errors.max}
				/>
			{/if}
			<div class="sm:col-span-2">
				<TextField
					name="fc-message"
					label={m.fc_rule_message()}
					bind:value={draft.rule.message}
					hint={m.fc_rule_message_hint()}
					maxlength={200}
				/>
			</div>
		</fieldset>
	{/if}

	<div
		class="sticky bottom-0 z-10 -mx-4 flex justify-end gap-2 border-t border-border bg-surface/95 px-4 py-3 backdrop-blur sm:col-span-2 sm:-mx-6 sm:px-6"
	>
		<button type="button" class="btn-secondary" onclick={oncancel}>{m.cancel()}</button>
		<button type="submit" class="btn-primary">{m.fc_apply()}</button>
	</div>
</form>

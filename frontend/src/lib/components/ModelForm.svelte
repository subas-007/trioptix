<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm, type SuperValidated } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { formFields, getModel, labelOf, type FieldDef, type UrlModel } from '#lib/utils/crud.ts';
	import { isShown, schemaFor } from '#lib/utils/schema.ts';
	import { applySchema, type FormSchema } from '#lib/utils/formSchema.ts';
	import { fieldGuide } from '#lib/utils/fieldHelp.ts';
	import type { Choice } from '#lib/types.ts';
	import ErrorBanner from './ErrorBanner.svelte';
	import AutocompleteSelect from './fields/AutocompleteSelect.svelte';
	import Checkbox from './fields/Checkbox.svelte';
	import DateField from './fields/DateField.svelte';
	import NumberField from './fields/NumberField.svelte';
	import EvidenceRefsField from './fields/EvidenceRefsField.svelte';
	import ReferencesField from './fields/ReferencesField.svelte';
	import Select from './fields/Select.svelte';
	import TextArea from './fields/TextArea.svelte';
	import TextField from './fields/TextField.svelte';

	type Msg = { type: 'success' | 'error'; text: string; id?: string };

	/** Generated from the registry + zod (Spec §11.2): client checks first, server errors land on fields. */
	let {
		urlModel,
		mode,
		data,
		action,
		choices = {},
		refs = {},
		permissionOptions = [],
		oncancel,
		onsaved,
		sticky = false,
		schema = null,
		optionsQuery = {}
	}: {
		urlModel: UrlModel;
		mode: 'create' | 'edit';
		data: SuperValidated<Record<string, unknown>, Msg>;
		action: string;
		choices?: Record<string, Choice[]>;
		refs?: Record<string, string>;
		permissionOptions?: Choice[];
		oncancel?: () => void;
		onsaved?: (msg: Msg) => void;
		/** Inline drawers: Save and Cancel stay at the bottom of the screen while the form scrolls. */
		sticky?: boolean;
		/** The module's form definition (release 2): labels, order, rules, custom fields. */
		schema?: FormSchema | null;
		/** Per field, the options query to use instead of the registry's (R3-3: a study's own parts). */
		optionsQuery?: Record<string, string>;
	} = $props();

	const def = $derived(applySchema(getModel(urlModel)!, schema));
	const fields = $derived(formFields(def, mode));

	// The form is created once per mounted component; the parent remounts it for another model.
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data, {
		// svelte-ignore state_referenced_locally
		validators: zod4Client(schemaFor(applySchema(getModel(urlModel)!, schema), mode)),
		dataType: 'form',
		resetForm: mode === 'create',
		invalidateAll: true,
		// An edit saves and redirects to the detail page: say so there, as a create does.
		onResult({ result }) {
			if (result.type === 'redirect' && mode === 'edit') toast.success(m.updated());
		},
		onUpdated({ form: f }) {
			const msg = f.message as Msg | undefined;
			if (f.valid && msg?.type === 'success') onsaved?.(msg);
		}
	});

	function endpointFor(field: FieldDef): string | undefined {
		const target = field.target ? getModel(field.target) : null;
		const query = optionsQuery[field.name] ?? field.optionsQuery;
		return target ? `/fe-api/${target.endpoint}/${query ? `?${query}` : ''}` : undefined;
	}

	function optionFor(field: FieldDef) {
		const target = field.target ? getModel(field.target) : null;
		return (obj: Record<string, unknown>): Choice => ({
			value: String(obj.id),
			label: target ? labelOf(target, obj) : String(obj.id)
		});
	}

	/** A picked row fills the named fields that are still empty; what was typed stays (FR-CTL-02). */
	function fillFrom(field: FieldDef) {
		const names = field.fills;
		if (!names) return undefined;
		return (row: Record<string, unknown>) => {
			for (const name of names) {
				const current = $form[name];
				const empty = current === undefined || current === null || current === '';
				// Through the store (not a copy), so the bound fields show the new values.
				if (empty && row[name] !== undefined && row[name] !== null) $form[name] = row[name];
			}
		};
	}

	function fieldErrors(name: string): string[] | undefined {
		return ($errors as Record<string, string[] | undefined>)[name];
	}

	/** Two columns (UI review): short fields side by side; long text, lists and explained fields across. */
	const WIDE_KINDS = new Set(['textarea', 'm2m', 'codenames', 'references', 'evidenceRefs', 'multiselect']);
	function fieldSpan(field: FieldDef): string {
		return WIDE_KINDS.has(field.kind ?? '') || field.hint ? 'sm:col-span-2' : '';
	}
</script>

<form
	method="POST"
	{action}
	{@attach fromAction(enhance)}
	novalidate
	class="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2"
>
	{#if $message?.type === 'error'}
		<div class="sm:col-span-2"><ErrorBanner messages={$message.text} /></div>
	{/if}

	{#each fields as field (field.name)}
		<!-- A field not applicable to the current values (showIf) is left out. -->
		{#if isShown(field, $form)}<div class={fieldSpan(field)}>
				{#if field.kind === 'textarea'}
					<TextArea
						name={field.name}
						label={field.label()}
						bind:value={$form[field.name]}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
						guide={fieldGuide(field)}
						required={field.required}
						placeholder={field.placeholder}
					/>
				{:else if field.kind === 'select'}
					<Select
						name={field.name}
						label={field.label()}
						bind:value={$form[field.name]}
						options={field.options ?? choices[field.choices ?? ''] ?? []}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
						guide={fieldGuide(field)}
						required={field.required}
					/>
				{:else if field.kind === 'checkbox'}
					<Checkbox
						name={field.name}
						label={field.label()}
						bind:checked={$form[field.name] as boolean}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
					/>
				{:else if field.kind === 'date'}
					<DateField
						name={field.name}
						label={field.label()}
						bind:value={$form[field.name] as string}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
						guide={fieldGuide(field)}
						required={field.required}
					/>
				{:else if field.kind === 'number'}
					<NumberField
						name={field.name}
						label={field.label()}
						bind:value={$form[field.name] as number}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
						guide={fieldGuide(field)}
						required={field.required}
						min={field.shape === 'hours' ? 0 : field.rule?.min}
						max={field.rule?.max}
						step="any"
						placeholder={field.placeholder}
					/>
				{:else if field.kind === 'references'}
					<ReferencesField
						name={field.name}
						label={field.label()}
						bind:value={$form[field.name] as string}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
					/>
				{:else if field.kind === 'evidenceRefs'}
					<EvidenceRefsField
						name={field.name}
						label={field.label()}
						bind:value={$form[field.name] as string}
						options={choices[field.choices ?? ''] ?? []}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
					/>
				{:else if field.kind === 'fk' || field.kind === 'm2m'}
					<AutocompleteSelect
						name={field.name}
						label={field.label()}
						multiple={field.kind === 'm2m'}
						bind:value={$form[field.name]}
						endpoint={endpointFor(field)}
						toOption={optionFor(field)}
						onpick={fillFrom(field)}
						{refs}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
						guide={fieldGuide(field)}
						required={field.required}
					/>
				{:else if field.kind === 'multiselect'}
					<AutocompleteSelect
						name={field.name}
						label={field.label()}
						multiple
						bind:value={$form[field.name]}
						options={field.options ?? choices[field.choices ?? ''] ?? []}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
						guide={fieldGuide(field)}
						required={field.required}
					/>
				{:else if field.kind === 'codenames'}
					<AutocompleteSelect
						name={field.name}
						label={field.label()}
						multiple
						bind:value={$form[field.name]}
						options={permissionOptions}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
						guide={fieldGuide(field)}
						required={field.required}
					/>
				{:else}
					<TextField
						name={field.name}
						label={field.label()}
						type={field.kind === 'email'
							? 'email'
							: field.kind === 'password'
								? 'password'
								: field.kind === 'url'
									? 'url'
									: 'text'}
						placeholder={field.placeholder ?? (field.kind === 'url' ? 'https://' : undefined)}
						autocomplete={field.kind === 'password'
							? 'new-password'
							: field.kind === 'email'
								? 'off'
								: undefined}
						maxlength={field.maxLength}
						bind:value={$form[field.name]}
						errors={fieldErrors(field.name)}
						hint={field.hint?.()}
						guide={fieldGuide(field)}
						required={field.required}
					/>
				{/if}
			</div>{/if}
	{/each}

	<div
		class={[
			'flex justify-end gap-2 sm:col-span-2',
			sticky
				? 'sticky bottom-0 z-10 -mx-4 border-t border-border bg-surface/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6'
				: 'pt-2'
		]}
	>
		{#if oncancel}
			<button type="button" class="btn-secondary" onclick={oncancel}>{m.cancel()}</button>
		{/if}
		<button type="submit" class="btn-primary" disabled={$submitting}>
			{$submitting ? m.saving() : m.save()}
		</button>
	</div>
</form>

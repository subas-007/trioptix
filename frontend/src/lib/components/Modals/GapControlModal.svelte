<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm, type SuperValidated } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { m } from '#lib/paraglide/messages.js';
	import { getModel, labelOf } from '#lib/utils/crud.ts';
	import { gapSchema, type GapForm, type GapMessage } from '#lib/utils/gap.ts';
	import type { Choice } from '#lib/types.ts';
	import ErrorBanner from '../ErrorBanner.svelte';
	import AutocompleteSelect from '../fields/AutocompleteSelect.svelte';
	import DateField from '../fields/DateField.svelte';
	import Select from '../fields/Select.svelte';
	import TextField from '../fields/TextField.svelte';
	import ModalFrame from './ModalFrame.svelte';

	/** "Create control from gap" (Spec §7.10): a to-do control, created and linked in one step. */
	let {
		open = $bindable(false),
		data,
		action,
		priorities,
		onsaved
	}: {
		open?: boolean;
		data: SuperValidated<GapForm, GapMessage>;
		action: string;
		priorities: Choice[];
		onsaved: (msg: GapMessage) => void;
	} = $props();

	const usersDef = getModel('users')!;
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data, {
		id: 'gap',
		validators: zod4Client(gapSchema),
		dataType: 'form',
		resetForm: true,
		// The page's own form may hold unsaved answers (the gap's result): keep them. The page
		// links the new control itself through onsaved.
		invalidateAll: false,
		onUpdated({ form: f }) {
			const msg = f.message as GapMessage | undefined;
			if (f.valid && msg?.type === 'success') {
				open = false;
				onsaved(msg);
			}
		}
	});
</script>

<ModalFrame bind:open title={m.gap_title()} description={m.gap_body()}>
	<form method="POST" {action} novalidate class="flex flex-col gap-4" {@attach fromAction(enhance)}>
		{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
		<TextField
			name="name"
			label={m.f_name()}
			required
			maxlength={200}
			bind:value={$form.name}
			errors={$errors.name}
		/>
		<AutocompleteSelect
			name="owner"
			label={m.f_owner()}
			multiple
			bind:value={$form.owner}
			endpoint="/fe-api/users/"
			toOption={(o) => ({ value: String(o.id), label: labelOf(usersDef, o) })}
			errors={$errors.owner as string[] | undefined}
		/>
		<DateField name="eta" label={m.f_eta()} bind:value={$form.eta} errors={$errors.eta} />
		<Select
			name="priority"
			label={m.f_priority()}
			options={priorities}
			bind:value={$form.priority}
			errors={$errors.priority}
		/>
		<div class="flex justify-end gap-2 pt-2">
			<button type="button" class="btn-secondary" onclick={() => (open = false)}>{m.cancel()}</button>
			<button type="submit" class="btn-primary" disabled={$submitting}>
				{$submitting ? m.saving() : m.gap_submit()}
			</button>
		</div>
	</form>
</ModalFrame>

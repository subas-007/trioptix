<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { LANGUAGES } from '#lib/utils/languages.ts';
	import { generalSchema, SCALE_OPTIONS } from './schema.ts';

	let { data } = $props();
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(generalSchema),
		resetForm: false,
		onUpdated({ form: f }) {
			if (f.message?.type === 'success') toast.success(f.message.text);
		}
	});
</script>

<section class="card max-w-2xl p-6">
	<form method="POST" {@attach fromAction(enhance)} novalidate class="flex flex-col gap-4">
		{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
		<fieldset disabled={!data.canChange} class="flex flex-col gap-4">
			<TextField
				name="currency"
				label={m.settings_currency()}
				required
				bind:value={$form.currency}
				errors={$errors.currency}
				maxlength={5}
			/>
			<Select
				name="default_language"
				label={m.settings_default_language()}
				required
				options={LANGUAGES}
				bind:value={$form.default_language}
				errors={$errors.default_language}
			/>
			<Select
				name="security_objective_scale"
				label={m.settings_scale()}
				required
				options={SCALE_OPTIONS.map((s) => ({ value: s.value, label: s.label() }))}
				hint={m.settings_scale_hint()}
				bind:value={$form.security_objective_scale}
				errors={$errors.security_objective_scale}
			/>
		</fieldset>
		{#if data.canChange}
			<div class="flex justify-end">
				<button type="submit" class="btn-primary" disabled={$submitting}>
					{$submitting ? m.saving() : m.save()}
				</button>
			</div>
		{/if}
	</form>
</section>

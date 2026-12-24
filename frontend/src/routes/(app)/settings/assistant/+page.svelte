<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';

	let { data, form } = $props();
	let saving = $state(false);
	const MODELS = [
		{ value: 'claude-opus-5-5', label: 'Claude Opus 5.5' },
		{ value: 'claude-sonnet-5-5', label: 'Claude Sonnet 5.5' },
		{ value: 'claude-haiku-5-5', label: 'Claude Haiku 5.5' },
		{ value: 'claude-fable-5-2', label: 'Claude Fable 5.2' }
	];
	const EFFORTS = $derived([
		{ value: 'low', label: m.ai_effort_low() },
		{ value: 'medium', label: m.ai_effort_medium() },
		{ value: 'high', label: m.ai_effort_high() }
	]);
</script>

<section class="card max-w-2xl p-6">
	<p class="mb-4 text-sm text-text-muted">{m.ai_settings_body()}</p>
	<form
		method="POST"
		class="flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			saving = true;
			return async ({ result, update }) => {
				saving = false;
				if (result.type === 'success') toast.success(m.settings_saved());
				await update({ reset: true });
			};
		})}
	>
		{#if form?.errors?.length}<ErrorBanner messages={form.errors} />{/if}
		<Checkbox
			name="enabled"
			label={m.ai_enabled()}
			hint={m.ai_enabled_hint()}
			checked={data.settings.enabled}
		/>
		<Select name="model" label={m.ai_model()} options={MODELS} value={data.settings.model} />
		<Select
			name="effort"
			label={m.ai_effort()}
			hint={m.ai_effort_hint()}
			options={EFFORTS}
			value={data.settings.effort}
		/>
		<TextField
			name="api_key"
			type="password"
			label={m.ai_api_key()}
			autocomplete="off"
			hint={data.settings.api_key_set
				? m.ai_api_key_set({ key: data.settings.api_key_set })
				: m.ai_api_key_hint()}
		/>
		{#if data.settings.api_key_set}
			<Checkbox name="remove_key" label={m.ai_remove_key()} />
		{/if}
		<div class="flex justify-end">
			<button type="submit" class="btn-primary" disabled={saving}>{saving ? m.saving() : m.save()}</button>
		</div>
	</form>
</section>

<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';

	let { data, form } = $props();
	let saving = $state(false);
	const LABELS: Record<string, () => string> = {
		compliance: () => m.nav_group_compliance(),
		risk: () => m.nav_group_risk(),
		assets: () => m.flag_assets(),
		vulnerabilities: () => m.flag_vulnerabilities(),
		evidence: () => m.flag_evidence(),
		patches: () => m.model_patch_plural(),
		threat_intel: () => m.model_threatindicator_plural(),
		third_party: () => m.nav_group_third_party(),
		incidents: () => m.model_incident_plural()
	};
</script>

<section class="card max-w-2xl p-6">
	<p class="mb-4 text-sm text-text-muted">{m.settings_flags_body()}</p>
	<form
		method="POST"
		class="flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			saving = true;
			return async ({ result, update }) => {
				saving = false;
				if (result.type === 'success') toast.success(m.settings_saved());
				await update({ reset: false });
			};
		})}
	>
		{#if form?.error}<ErrorBanner messages={form.error} />{/if}
		<fieldset disabled={!data.canChange} class="flex flex-col gap-3">
			<legend class="sr-only">{m.settings_feature_flags()}</legend>
			{#each Object.entries(data.flags) as [key, enabled] (key)}
				<Checkbox name={key} label={LABELS[key]?.() ?? key} checked={enabled} />
			{/each}
		</fieldset>
		{#if data.canChange}
			<div class="flex justify-end">
				<button type="submit" class="btn-primary" disabled={saving}>{saving ? m.saving() : m.save()}</button>
			</div>
		{/if}
	</form>
</section>

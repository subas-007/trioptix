<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale, setLocale } from '#lib/paraglide/runtime.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import { LANGUAGES } from '#lib/utils/languages.ts';
	import type { Lang, Theme } from '#lib/types.ts';

	let { data, form } = $props();
	// svelte-ignore state_referenced_locally
	let theme = $state(data.theme);
	// svelte-ignore state_referenced_locally
	let lang = $state(data.lang);
	// svelte-ignore state_referenced_locally
	let emailOn = $state(data.emailEnabled);
	let saving = $state(false);
	const themes = $derived([
		{ value: 'light', label: m.theme_light() },
		{ value: 'dark', label: m.theme_dark() },
		{ value: 'system', label: m.theme_system() }
	]);
</script>

<section class="card max-w-2xl p-6">
	<form
		method="POST"
		class="flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			saving = true;
			return async ({ result, update }) => {
				saving = false;
				if (result.type !== 'success') return update({ reset: false });
				// The theme applies at once; a new language needs the page rendered again.
				document.documentElement.classList.remove('light', 'dark', 'system');
				document.documentElement.classList.add(theme as Theme);
				if (lang !== getLocale()) setLocale(lang as Lang);
				else toast.success(m.preferences_saved());
			};
		})}
	>
		{#if form?.error}<ErrorBanner messages={form.error} />{/if}
		<Select name="theme" label={m.theme()} required options={themes} bind:value={theme} />
		<Select name="lang" label={m.language()} required options={LANGUAGES} bind:value={lang} />
		<Checkbox
			name="email_notifications"
			label={m.nt_email_pref()}
			hint={data.emailConfigured ? m.nt_email_pref_hint() : m.nt_email_off_server()}
			bind:checked={emailOn}
		/>
		<div class="flex justify-end">
			<button type="submit" class="btn-primary" disabled={saving}>{saving ? m.saving() : m.save()}</button>
		</div>
	</form>
</section>

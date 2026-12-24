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
		{#if data.choices.length}
			<fieldset class="flex flex-col gap-2" aria-describedby="choices-hint">
				<legend class="text-sm font-medium text-text">{m.nt_choices_title()}</legend>
				<p id="choices-hint" class="hint">{m.nt_choices_hint()}</p>
				<div class="overflow-x-auto rounded-md border border-border">
					<table class="w-full text-left text-sm">
						<thead class="border-b border-border bg-page text-text-muted">
							<tr>
								<th scope="col" class="h-10 px-4 font-medium">{m.nt_col_event()}</th>
								<th scope="col" class="h-10 px-4 text-center font-medium">{m.nt_col_in_app()}</th>
								<th scope="col" class="h-10 px-4 text-center font-medium">{m.nt_col_email()}</th>
							</tr>
						</thead>
						<tbody>
							{#each data.choices as choice (choice.kind)}
								<tr class="border-b border-border last:border-0">
									<th scope="row" class="h-11 px-4 py-2 font-normal text-text">
										<input type="hidden" name="kind" value={choice.kind} />
										{choice.label}
									</th>
									<td class="h-11 px-4 py-2 text-center">
										<input
											type="checkbox"
											name="in_app:{choice.kind}"
											class="size-4 rounded-sm border-border-input accent-primary"
											checked={choice.in_app}
											aria-label={m.nt_choice_in_app({ event: choice.label })}
										/>
									</td>
									<td class="h-11 px-4 py-2 text-center">
										<input
											type="checkbox"
											name="email:{choice.kind}"
											class="size-4 rounded-sm border-border-input accent-primary"
											checked={choice.email}
											aria-label={m.nt_choice_email({ event: choice.label })}
										/>
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
			</fieldset>
		{/if}
		<div class="flex justify-end">
			<button type="submit" class="btn-primary" disabled={saving}>{saving ? m.saving() : m.save()}</button>
		</div>
	</form>
</section>

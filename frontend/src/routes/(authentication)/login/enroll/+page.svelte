<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import RecoveryCodes from '#lib/components/RecoveryCodes.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';

	let { data, form } = $props();
	let busy = $state(false);
</script>

<svelte:head><title>{m.tf_enroll_title()} · {m.product_name()}</title></svelte:head>

<h2 class="text-xl font-semibold text-text">{m.tf_enroll_title()}</h2>

{#if form?.codes}
	<p class="mt-1 mb-6 text-sm text-text-muted">{m.tf_enroll_done()}</p>
	<RecoveryCodes codes={form.codes} />
	<a class="btn-primary mt-6 w-full" href={form.next}>{m.tf_continue()}</a>
{:else if data.signedIn}
	<a class="btn-primary mt-6 w-full" href="/">{m.tf_continue()}</a>
{:else if !data.app || (form && 'expired' in form && form.expired)}
	<p class="mt-1 mb-6 text-sm text-text-muted">{m.tf_expired()}</p>
	<a class="btn-primary w-full" href="/login">{m.back_to_sign_in()}</a>
{:else}
	<p class="mt-1 mb-6 text-sm text-text-muted">{m.tf_enroll_subtitle()}</p>
	<div class="flex flex-col items-center gap-3">
		<img src={data.app.qr} alt={m.tf_qr_alt()} class="size-44 rounded-md bg-white p-2" />
		<p class="text-center text-xs text-text-muted">
			{m.tf_secret_label()} <code class="font-mono text-text select-all">{data.app.secret}</code>
		</p>
	</div>
	<form
		method="POST"
		class="mt-6 flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			busy = true;
			return async ({ update }) => {
				busy = false;
				await update({ reset: false });
			};
		})}
	>
		{#if form?.error}<ErrorBanner messages={form.error} />{/if}
		<TextField
			name="code"
			label={m.tf_code_label()}
			autocomplete="one-time-code"
			inputmode="numeric"
			required
		/>
		<button type="submit" class="btn-primary w-full" disabled={busy}>{m.tf_enroll_confirm()}</button>
	</form>
{/if}

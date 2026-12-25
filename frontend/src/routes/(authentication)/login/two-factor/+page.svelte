<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { getCredential, webauthnAvailable } from '#lib/utils/webauthn.ts';

	let { data, form } = $props();
	let useRecovery = $state(false);
	let busy = $state(false);
	let keyError = $state('');
	let credential = $state('');
	let keyForm: HTMLFormElement | undefined = $state();
	const hasApp = $derived(data.methods.includes('totp'));
	const hasKey = $derived(data.methods.includes('security_key'));
	const hasRecovery = $derived(data.methods.includes('recovery_code'));

	async function useKey() {
		keyError = '';
		busy = true;
		try {
			const res = await fetch('/login/two-factor/options', { method: 'POST' });
			if (!res.ok) throw new Error('options');
			const { options } = (await res.json()) as { options: Record<string, unknown> };
			credential = JSON.stringify(await getCredential(options));
			// The hidden field must hold the answer before the form is sent.
			await Promise.resolve();
			keyForm?.requestSubmit();
		} catch {
			keyError = m.tf_key_failed();
			busy = false;
		}
	}
</script>

<svelte:head><title>{m.tf_title()} · {m.product_name()}</title></svelte:head>

<h2 class="text-xl font-semibold text-text">{m.tf_title()}</h2>
<p class="mt-1 mb-6 text-sm text-text-muted">
	{useRecovery ? m.tf_recovery_subtitle() : hasApp ? m.tf_subtitle() : m.tf_key_subtitle()}
</p>

{#if form?.error}<div class="mb-4"><ErrorBanner messages={form.error} /></div>{/if}

{#if form && 'expired' in form && form.expired}
	<a class="btn-primary w-full" href="/login">{m.back_to_sign_in()}</a>
{:else}
	{#if hasApp || useRecovery}
		<form
			method="POST"
			action="?/code"
			class="flex flex-col gap-4"
			{@attach fromAction(enhance, () => () => {
				busy = true;
				return async ({ update }) => {
					busy = false;
					await update();
				};
			})}
		>
			{#if useRecovery}
				<TextField name="recovery_code" label={m.tf_recovery_label()} autocomplete="off" required />
			{:else}
				<TextField
					name="code"
					label={m.tf_code_label()}
					autocomplete="one-time-code"
					inputmode="numeric"
					required
				/>
			{/if}
			<button type="submit" class="btn-primary w-full" disabled={busy}>
				{busy ? m.signing_in() : m.tf_verify()}
			</button>
		</form>
	{/if}

	{#if hasKey && !useRecovery}
		<form method="POST" action="?/key" bind:this={keyForm} class="mt-4" {@attach fromAction(enhance)}>
			<input type="hidden" name="credential" value={credential} />
			{#if keyError}<div class="mb-3"><ErrorBanner messages={keyError} /></div>{/if}
			<button
				type="button"
				class={hasApp ? 'btn-secondary w-full' : 'btn-primary w-full'}
				disabled={busy || !webauthnAvailable()}
				onclick={useKey}
			>
				{m.tf_use_key()}
			</button>
		</form>
	{/if}

	{#if hasRecovery}
		<p class="mt-6 text-center text-sm">
			<button type="button" class="link" onclick={() => (useRecovery = !useRecovery)}>
				{useRecovery ? m.tf_back_to_code() : m.tf_use_recovery()}
			</button>
		</p>
	{/if}
	<p class="mt-2 text-center text-sm">
		<a class="link" href="/login">{m.back_to_sign_in()}</a>
	</p>
{/if}

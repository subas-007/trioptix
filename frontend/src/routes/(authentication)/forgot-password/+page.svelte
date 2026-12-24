<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { forgotSchema } from './schema.ts';

	let { data } = $props();
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(forgotSchema),
		resetForm: false
	});
</script>

<svelte:head><title>{m.forgot_title()} · {m.product_name()}</title></svelte:head>

<h2 class="text-xl font-semibold text-text">{m.forgot_title()}</h2>
{#if !data.available}
	<p class="mt-1 mb-6 text-sm text-text-muted">{m.forgot_unavailable()}</p>
{:else if $message?.type === 'success'}
	<p role="status" class="mt-1 mb-6 text-sm text-text">{$message.text}</p>
{:else}
	<p class="mt-1 mb-6 text-sm text-text-muted">{m.forgot_subtitle()}</p>
	<form method="POST" {@attach fromAction(enhance)} novalidate class="flex flex-col gap-4">
		{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
		<TextField
			name="email"
			type="email"
			label={m.email()}
			autocomplete="username"
			required
			bind:value={$form.email}
			errors={$errors.email}
		/>
		<button type="submit" class="btn-primary w-full" disabled={$submitting}>
			{$submitting ? m.forgot_sending() : m.forgot_send()}
		</button>
	</form>
{/if}

<p class="mt-6 text-center text-sm">
	<a class="link" href="/login">{m.back_to_sign_in()}</a>
</p>

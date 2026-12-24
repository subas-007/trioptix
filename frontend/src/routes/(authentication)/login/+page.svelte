<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { loginSchema } from './schema.ts';

	let { data } = $props();
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(loginSchema),
		resetForm: false
	});
</script>

<svelte:head><title>{m.login_title()} · {m.product_name()}</title></svelte:head>

<h2 class="text-xl font-semibold text-text">{m.login_title()}</h2>
<p class="mt-1 mb-6 text-sm text-text-muted">{m.login_subtitle()}</p>

<form method="POST" {@attach fromAction(enhance)} novalidate class="flex flex-col gap-4">
	<ErrorBanner messages={$message} />
	<TextField
		name="email"
		type="email"
		label={m.email()}
		autocomplete="username"
		required
		bind:value={$form.email}
		errors={$errors.email}
	/>
	<TextField
		name="password"
		type="password"
		label={m.password()}
		autocomplete="current-password"
		required
		bind:value={$form.password}
		errors={$errors.password}
	/>
	<button type="submit" class="btn-primary w-full" disabled={$submitting}>
		{$submitting ? m.signing_in() : m.sign_in()}
	</button>
</form>

{#if data.resetAvailable}
	<p class="mt-6 text-center text-sm">
		<a class="link" href="/forgot-password">{m.forgot_password_link()}</a>
	</p>
{/if}
{#if data.firstRun}
	<p class="mt-6 text-center text-sm">
		<a class="link" href="/first-run">{m.first_run_link()}</a>
	</p>
{/if}

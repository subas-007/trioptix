<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { resetSchema } from './schema.ts';

	let { data } = $props();
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(resetSchema)
	});
</script>

<svelte:head><title>{m.reset_title()} · {m.product_name()}</title></svelte:head>

{#if $message?.type === 'success'}
	<h2 class="text-xl font-semibold text-text">{m.reset_title()}</h2>
	<p role="status" class="mt-1 text-sm text-text">{$message.text}</p>
	<p class="mt-6 text-center text-sm"><a class="link" href="/login">{m.sign_in()}</a></p>
{:else if $message?.type === 'invalid'}
	<h2 class="text-xl font-semibold text-text">{m.link_invalid()}</h2>
	<p class="mt-1 text-sm text-text-muted">{m.link_invalid_body()}</p>
	<p class="mt-6 text-center text-sm"><a class="link" href="/forgot-password">{m.forgot_title()}</a></p>
{:else}
	<h2 class="text-xl font-semibold text-text">{m.reset_title()}</h2>
	<p class="mt-1 mb-6 text-sm text-text-muted">{m.reset_subtitle()}</p>
	<form method="POST" {@attach fromAction(enhance)} novalidate class="flex flex-col gap-4">
		{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
		<TextField
			name="new_password"
			type="password"
			label={m.new_password()}
			autocomplete="new-password"
			required
			hint={m.password_rules()}
			bind:value={$form.new_password}
			errors={$errors.new_password}
		/>
		<button type="submit" class="btn-primary w-full" disabled={$submitting}>
			{$submitting ? m.saving() : m.reset_submit()}
		</button>
	</form>
	<p class="mt-6 text-center text-sm"><a class="link" href="/login">{m.back_to_sign_in()}</a></p>
{/if}

<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { inviteSchema } from './schema.ts';

	let { data } = $props();
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(inviteSchema),
		resetForm: false
	});
	const title = m.invite_title({ product: m.product_name() });
</script>

<svelte:head><title>{title} · {m.product_name()}</title></svelte:head>

{#if !data.invitation}
	<h2 class="text-xl font-semibold text-text">{m.link_invalid()}</h2>
	<p class="mt-1 text-sm text-text-muted">{m.link_invalid_body()}</p>
	<p class="mt-6 text-center text-sm"><a class="link" href="/login">{m.back_to_sign_in()}</a></p>
{:else}
	<h2 class="text-xl font-semibold text-text">{title}</h2>
	<p class="mt-1 mb-6 text-sm text-text-muted">
		{m.invite_subtitle({ group: data.invitation.group, email: data.invitation.email })}
	</p>
	<form method="POST" {@attach fromAction(enhance)} novalidate class="flex flex-col gap-4">
		{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
		<input type="hidden" name="username" autocomplete="username" value={data.invitation.email} />
		<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
			<TextField
				name="first_name"
				label={m.f_first_name()}
				autocomplete="given-name"
				maxlength={150}
				bind:value={$form.first_name}
				errors={$errors.first_name}
			/>
			<TextField
				name="last_name"
				label={m.f_last_name()}
				autocomplete="family-name"
				maxlength={150}
				bind:value={$form.last_name}
				errors={$errors.last_name}
			/>
		</div>
		<TextField
			name="password"
			type="password"
			label={m.password()}
			autocomplete="new-password"
			required
			hint={m.password_rules()}
			bind:value={$form.password}
			errors={$errors.password}
		/>
		<button type="submit" class="btn-primary w-full" disabled={$submitting}>
			{$submitting ? m.invite_creating() : m.invite_submit()}
		</button>
	</form>
{/if}

<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm, type SuperValidated } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import type { z } from 'zod';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { adminSchema } from './schema.ts';

	let { data }: { data: SuperValidated<z.infer<typeof adminSchema>, string> } = $props();
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data, {
		validators: zod4Client(adminSchema),
		resetForm: false
	});
</script>

<form method="POST" action="?/admin" {@attach fromAction(enhance)} novalidate class="flex flex-col gap-4">
	<ErrorBanner messages={$message} />
	<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
		<TextField
			name="first_name"
			label={m.first_name()}
			autocomplete="given-name"
			bind:value={$form.first_name}
			errors={$errors.first_name}
		/>
		<TextField
			name="last_name"
			label={m.last_name()}
			autocomplete="family-name"
			bind:value={$form.last_name}
			errors={$errors.last_name}
		/>
	</div>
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
		autocomplete="new-password"
		required
		hint={m.password_rules()}
		bind:value={$form.password}
		errors={$errors.password}
	/>
	<button type="submit" class="btn-primary w-full" disabled={$submitting}>
		{$submitting ? m.saving() : m.action_continue()}
	</button>
</form>

<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm, type SuperValidated } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import type { z } from 'zod';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { domainSchema } from './schema.ts';

	let { data }: { data: SuperValidated<z.infer<typeof domainSchema>, string> } = $props();
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data, {
		validators: zod4Client(domainSchema),
		resetForm: false
	});
</script>

<form
	method="POST"
	action="?step=2&/domain"
	{@attach fromAction(enhance)}
	novalidate
	class="flex flex-col gap-4"
>
	<ErrorBanner messages={$message} />
	<TextField
		name="domain"
		label={m.domain_name()}
		required
		bind:value={$form.domain}
		errors={$errors.domain}
	/>
	<TextField
		name="perimeter"
		label={m.perimeter_name()}
		required
		bind:value={$form.perimeter}
		errors={$errors.perimeter}
	/>
	<button type="submit" class="btn-primary w-full" disabled={$submitting}>
		{$submitting ? m.saving() : m.action_continue()}
	</button>
</form>

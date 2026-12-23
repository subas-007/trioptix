<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { passwordSchema } from './schema.ts';

	let { data } = $props();
	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(passwordSchema),
		onUpdated({ form: f }) {
			if (f.message?.type === 'success') toast.success(f.message.text);
		}
	});
</script>

<section class="card max-w-xl p-6">
	<form method="POST" {@attach fromAction(enhance)} novalidate class="flex flex-col gap-4">
		{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
		<TextField
			name="old_password"
			type="password"
			label={m.old_password()}
			autocomplete="current-password"
			required
			bind:value={$form.old_password}
			errors={$errors.old_password}
		/>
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
		<div class="flex justify-end">
			<button type="submit" class="btn-primary" disabled={$submitting}>
				{$submitting ? m.saving() : m.change_password()}
			</button>
		</div>
	</form>
</section>

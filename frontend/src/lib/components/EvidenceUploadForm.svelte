<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from './ErrorBanner.svelte';
	import FileInput from './fields/FileInput.svelte';
	import TextArea from './fields/TextArea.svelte';
	import TextField from './fields/TextField.svelte';

	interface UploadErrors {
		fields: Record<string, string[]>;
		form: string[];
	}

	/**
	 * Uploads a file and/or a link (Spec §6.6, LG-16). With `withName` it creates a new evidence (the
	 * requirement page); without, a new revision of the evidence on the page. The server checks again.
	 */
	let {
		action,
		withName = false,
		errors = null,
		submitLabel,
		onuploaded,
		oncancel,
		invalidate = true,
		sticky = false
	}: {
		action: string;
		withName?: boolean;
		errors?: UploadErrors | null;
		submitLabel: string;
		onuploaded?: (saved: { id: string; str: string }) => void;
		/** In a dialog: shows Cancel beside the submit button, as the other dialogs do. */
		oncancel?: () => void;
		/** Reload the page after an upload; off where the page holds unsaved answers. */
		invalidate?: boolean;
		/** In an inline drawer: the action bar stays at the bottom of the screen. */
		sticky?: boolean;
	} = $props();

	let files = $state<FileList | null>(null);
	let name = $state('');
	let link = $state('');
	let observation = $state('');
	let busy = $state(false);
</script>

<form
	method="POST"
	{action}
	enctype="multipart/form-data"
	novalidate
	class="flex flex-col gap-4"
	{@attach fromAction(enhance, () => () => {
		busy = true;
		return async ({ result, update }) => {
			busy = false;
			if (result.type === 'success') {
				toast.success(m.evidence_uploaded());
				files = null;
				name = '';
				link = '';
				observation = '';
				const saved = (result.data ?? {}) as { id?: string; str?: string };
				onuploaded?.({ id: String(saved.id ?? ''), str: String(saved.str ?? '') });
			}
			await update({ reset: result.type === 'success', invalidateAll: invalidate });
		};
	})}
>
	{#if errors?.form.length}<ErrorBanner messages={errors.form} />{/if}
	{#if withName}
		<TextField
			name="name"
			label={m.f_name()}
			required
			maxlength={200}
			bind:value={name}
			errors={errors?.fields.name}
		/>
	{/if}
	<FileInput
		name="attachment"
		label={m.evidence_file()}
		hint={m.evidence_file_hint()}
		errors={errors?.fields.attachment}
		bind:files
	/>
	<TextField
		name="link"
		label={m.f_link()}
		hint={m.hint_link()}
		maxlength={2048}
		bind:value={link}
		errors={errors?.fields.link}
	/>
	<TextArea
		name="observation"
		label={m.f_observation()}
		bind:value={observation}
		errors={errors?.fields.observation}
	/>
	<div
		class={[
			'flex justify-end gap-2',
			sticky &&
				'sticky bottom-0 z-10 -mx-4 border-t border-border bg-surface/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6'
		]}
	>
		{#if oncancel}
			<button type="button" class="btn-secondary" onclick={oncancel}>{m.cancel()}</button>
		{/if}
		<button type="submit" class="btn-primary" disabled={busy || (!files?.length && !link.trim())}>
			{busy ? m.uploading() : submitLabel}
		</button>
	</div>
</form>

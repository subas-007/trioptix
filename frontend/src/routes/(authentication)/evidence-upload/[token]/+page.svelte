<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import FileInput from '#lib/components/fields/FileInput.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { formatDate } from '#lib/utils/format.ts';

	let { data, form } = $props();
	let files = $state<FileList | null>(null);
	let busy = $state(false);
	const left = $derived(form && 'left' in form ? Number(form.left) : (data.request?.uploads_left ?? 0));
	const fields = $derived(
		form && 'fields' in form ? (form.fields as Record<string, string[]>) : ({} as Record<string, string[]>)
	);
</script>

<svelte:head><title>{data.title} · {m.product_name()}</title></svelte:head>

{#if !data.request}
	<h2 class="text-xl font-semibold text-text">{m.link_invalid()}</h2>
	<p class="mt-1 text-sm text-text-muted">{m.er_link_invalid_body()}</p>
{:else}
	<h2 class="text-xl font-semibold text-text">{data.title}</h2>
	<p class="mt-1 text-sm text-text-muted">
		{data.request.requested_by
			? m.er_public_asks({ who: data.request.requested_by, evidence: data.request.evidence })
			: m.er_public_asks_anon({ evidence: data.request.evidence })}
	</p>
	{#if data.request.note}
		<p
			class="mt-3 rounded-md border border-border bg-page p-3 text-sm break-words whitespace-pre-line text-text"
		>
			{data.request.note}
		</p>
	{/if}
	{#if form && 'sent' in form}
		<p role="status" class="mt-4 text-sm font-medium text-text">
			{m.er_public_sent({ name: String(form.sent) })}
		</p>
	{/if}
	{#if left > 0}
		<p class="mt-4 mb-6 text-sm text-text-muted">
			{m.er_public_left({ count: left, date: formatDate(data.request.expires_at) })}
		</p>
		<form
			method="POST"
			enctype="multipart/form-data"
			novalidate
			class="flex flex-col gap-4"
			{@attach fromAction(enhance, () => () => {
				busy = true;
				return async ({ result, update }) => {
					busy = false;
					if (result.type === 'success') files = null;
					await update({ reset: result.type === 'success' });
				};
			})}
		>
			{#if form && 'formError' in form && form.formError}<ErrorBanner
					messages={String(form.formError)}
				/>{/if}
			<TextField
				name="submitted_by"
				label={m.er_public_who()}
				autocomplete="name"
				maxlength={200}
				required
				value={form && 'submittedBy' in form ? String(form.submittedBy) : ''}
				errors={fields.submitted_by}
			/>
			<FileInput
				name="attachment"
				label={m.er_public_file()}
				hint={m.er_public_file_hint({ size: data.request.max_size_mb })}
				required
				errors={fields.attachment?.length ? fields.attachment : null}
				bind:files
			/>
			<TextArea name="observation" label={m.er_public_message()} maxlength={2000} />
			<button type="submit" class="btn-primary w-full" disabled={busy || !files?.length}>
				{busy ? m.uploading() : m.er_public_send()}
			</button>
		</form>
	{:else}
		<p class="mt-4 text-sm text-text-muted">{m.er_public_done()}</p>
	{/if}
{/if}

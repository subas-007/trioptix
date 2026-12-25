<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { untrack } from 'svelte';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import FileInput from '#lib/components/fields/FileInput.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import QuestionAnswers, { type Answers } from '#lib/components/QuestionAnswers.svelte';
	import { formatBytes, formatDate } from '#lib/utils/format.ts';

	/** R3-2: a questionnaire answered through its link: save a draft, attach files, submit. */
	let { data, form } = $props();
	const link = $derived(data.link);
	// The answers being typed: kept across saves (the page reloads its data after each one).
	let answers = $state<Answers>(untrack(() => ({ ...(data.link?.answers ?? {}) })));
	let files = $state<FileList | null>(null);
	let busy = $state(false);
	const fields = $derived(
		(form && 'fields' in form ? form.fields : {}) as Record<string, string[] | undefined>
	);
	const formError = $derived(form && 'formError' in form && form.formError ? String(form.formError) : null);
	// Every write keeps what was typed: the page reloads its data, never the answers being edited.
	const submitting = () => () => {
		busy = true;
		return async ({ update }: { update: (o?: { reset?: boolean }) => Promise<void> }) => {
			busy = false;
			await update({ reset: false });
		};
	};
</script>

<svelte:head><title>{data.title} · {m.product_name()}</title></svelte:head>

{#if !link}
	<h2 class="text-xl font-semibold text-text">{m.link_invalid()}</h2>
	<p class="mt-1 text-sm text-text-muted">{m.qp_link_invalid_body()}</p>
{:else}
	<h2 class="text-xl font-semibold text-text">{link.title}</h2>
	<p class="mt-1 text-sm text-text-muted">
		{link.sent_by ? m.qp_sent_by({ who: link.sent_by }) : m.qp_sent_anon()}
		{#if link.editable}· {m.qp_until({ date: formatDate(link.expires_at) })}{/if}
	</p>
	{#if link.intro}
		<p class="mt-3 text-sm break-words whitespace-pre-line text-text">{link.intro}</p>
	{/if}
	{#if link.note}
		<p
			class="mt-3 rounded-md border border-border bg-page p-3 text-sm break-words whitespace-pre-line text-text"
		>
			{link.note}
		</p>
	{/if}
	{#if link.return_note}
		<div
			class="mt-3 rounded-md border border-warning-fg bg-warning-bg p-3 text-sm text-warning-fg"
			role="note"
		>
			<p class="font-medium">{m.qp_returned()}</p>
			<p class="mt-1 break-words whitespace-pre-line">{link.return_note}</p>
		</div>
	{/if}

	{#if !link.editable}
		<p role="status" class="mt-4 text-sm font-medium text-text">
			{m.qp_submitted({ who: link.submitted_by, date: formatDate(link.submitted_at) })}
		</p>
	{:else if form && 'saved' in form && form.saved && !('uploaded' in form)}
		<p role="status" class="mt-4 text-sm font-medium text-text">{m.qp_draft_saved()}</p>
	{/if}
	{#if formError}<div class="mt-4"><ErrorBanner messages={formError} /></div>{/if}

	<form
		method="POST"
		action="?/draft"
		novalidate
		class="mt-6 flex flex-col gap-6"
		{@attach fromAction(enhance, submitting)}
	>
		<QuestionAnswers questions={link.questions} bind:answers disabled={!link.editable} />
		{#if link.editable}
			<TextField
				name="submitted_by"
				label={m.qp_who()}
				hint={m.qp_who_hint()}
				autocomplete="name"
				maxlength={200}
				value={form && 'submittedBy' in form ? String(form.submittedBy) : link.recipient_name}
				errors={fields.submitted_by}
			/>
			<div class="flex flex-col gap-2 sm:flex-row sm:justify-end">
				<button type="submit" class="btn-secondary" disabled={busy}>{m.qp_save_draft()}</button>
				<button type="submit" formaction="?/submit" class="btn-primary" disabled={busy}>
					{m.qp_submit()}
				</button>
			</div>
		{/if}
	</form>

	<section aria-labelledby="qp-files" class="mt-8 flex flex-col gap-3">
		<h3 id="qp-files" class="text-base font-semibold text-text">{m.qr_files_title()}</h3>
		{#if link.files.length}
			<ul class="divide-y divide-border rounded-md border border-border">
				{#each link.files as file (file.id)}
					<li class="flex items-center justify-between gap-4 px-3 py-2 text-sm">
						<span class="text-text">
							{file.filename} <span class="text-text-muted">· {formatBytes(file.size)}</span>
						</span>
						{#if link.editable}
							<form method="POST" action="?/removeFile" {@attach fromAction(enhance, submitting)}>
								<input type="hidden" name="file" value={file.id} />
								<button
									type="submit"
									class="btn-ghost h-8 text-danger-text hover:text-danger-text"
									aria-label="{m.remove()} {file.filename}"
									disabled={busy}
								>
									{m.remove()}
								</button>
							</form>
						{/if}
					</li>
				{/each}
			</ul>
		{:else}
			<p class="text-sm text-text-muted">{m.qr_no_files()}</p>
		{/if}
		{#if link.editable && link.files.length < link.max_files}
			<form
				method="POST"
				action="?/upload"
				enctype="multipart/form-data"
				novalidate
				class="flex flex-col gap-3"
				{@attach fromAction(enhance, () => () => {
					busy = true;
					return async ({ result, update }) => {
						busy = false;
						if (result.type === 'success') files = null;
						await update({ reset: result.type === 'success' });
					};
				})}
			>
				<FileInput
					name="attachment"
					label={m.qp_attach()}
					hint={m.er_public_file_hint({ size: link.max_size_mb })}
					errors={fields.attachment?.length ? fields.attachment : null}
					bind:files
				/>
				<div class="flex justify-end">
					<button type="submit" class="btn-secondary" disabled={busy || !files?.length}>
						{busy ? m.uploading() : m.qp_attach_button()}
					</button>
				</div>
			</form>
		{/if}
	</section>
{/if}

<script lang="ts">
	import type { SubmitFunction } from '$app/forms';
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import ConfirmModal from '#lib/components/Modals/ConfirmModal.svelte';
	import ModalFrame from '#lib/components/Modals/ModalFrame.svelte';
	import QuestionAnswers from '#lib/components/QuestionAnswers.svelte';
	import ResultBadge from '#lib/components/ResultBadge.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import { formatBytes, formatDate } from '#lib/utils/format.ts';

	/** R3-2: the answers that came back through a questionnaire link, read-only here. */
	let { data, form } = $props();
	const sent = $derived(data.sent);
	const canChange = $derived(Boolean(sent.permissions?.change));
	const working = $derived(sent.link_state === 'open' || sent.link_state === 'submitted');
	const actionError = $derived(form && 'actionError' in form ? String(form.actionError) : null);
	const stateLabel: Record<string, () => string> = {
		open: () => m.qr_state_open(),
		submitted: () => m.qr_state_submitted(),
		expired: () => m.qr_state_expired(),
		revoked: () => m.qr_state_revoked()
	};
	const statusLabel: Record<string, () => string> = {
		sent: () => m.qr_status_sent(),
		draft: () => m.qr_status_draft(),
		submitted: () => m.qr_status_submitted(),
		returned: () => m.qr_status_returned()
	};
	const resultLabel: Record<string, () => string> = {
		compliant: () => m.qr_res_compliant(),
		partially_compliant: () => m.qr_res_partial(),
		non_compliant: () => m.qr_res_non_compliant(),
		not_applicable: () => m.qr_res_not_applicable(),
		not_assessed: () => m.qr_res_not_assessed()
	};

	let backOpen = $state(false);
	let backBusy = $state(false);
	let revokeOpen = $state(false);
	let revokeForm = $state<HTMLFormElement | null>(null);
	type Payload = Record<string, unknown> | undefined;
	const done = (text: string, after: () => void) => (): SubmitFunction<Payload, Payload> => () => {
		return async ({ result, update }) => {
			if (result.type === 'success') {
				toast.success(text);
				after();
			}
			await update();
		};
	};
</script>

<div class="flex max-w-4xl flex-col gap-6">
	<section class="card p-6">
		<div class="flex flex-wrap items-start justify-between gap-4">
			<div>
				<h2 class="text-base font-semibold text-text">{sent.title}</h2>
				<p class="mt-1 text-sm text-text-muted">
					{[sent.recipient_name, sent.recipient_email].filter(Boolean).join(' · ') || m.qr_no_recipient()}
				</p>
			</div>
			{#if canChange && working}
				<div class="flex flex-wrap gap-2">
					{#if sent.status === 'submitted'}
						<button type="button" class="btn-secondary" onclick={() => (backOpen = true)}>
							{m.qr_send_back()}
						</button>
					{/if}
					<button type="button" class="btn-secondary" onclick={() => (revokeOpen = true)}>
						{m.qr_revoke()}
					</button>
				</div>
			{/if}
		</div>
		{#if actionError}<div class="mt-4"><ErrorBanner messages={actionError} /></div>{/if}
		<dl class="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
			<div>
				<dt class="text-text-muted">{m.f_status()}</dt>
				<dd class="text-text">{statusLabel[sent.status]?.() ?? sent.status}</dd>
			</div>
			<div>
				<dt class="text-text-muted">{m.qf_link()}</dt>
				<dd class="text-text">{stateLabel[sent.link_state]?.() ?? sent.link_state}</dd>
			</div>
			<div>
				<dt class="text-text-muted">{m.qr_expires()}</dt>
				<dd class="text-text">{formatDate(sent.expires_at)}</dd>
			</div>
			<div>
				<dt class="text-text-muted">{m.ca_result()}</dt>
				<dd>
					{#if sent.result}
						<ResultBadge result={sent.result} label={resultLabel[sent.result]?.() ?? sent.result} />
					{:else}<span class="text-text">—</span>{/if}
				</dd>
			</div>
			<div>
				<dt class="text-text-muted">{m.metric_score()}</dt>
				<dd class="text-text">{sent.score ?? '—'}</dd>
			</div>
			<div>
				<dt class="text-text-muted">{m.qf_submitted_at()}</dt>
				<dd class="text-text">
					{sent.submitted_at ? `${formatDate(sent.submitted_at)} · ${sent.submitted_by}` : '—'}
				</dd>
			</div>
		</dl>
		{#if sent.status === 'returned' && sent.return_note}
			<p class="mt-4 text-sm text-text">
				<span class="text-text-muted">{m.qr_returned_with()}</span>
				{sent.return_note}
			</p>
		{/if}
	</section>

	<section aria-labelledby="qr-answers" class="card p-6">
		<h2 id="qr-answers" class="mb-4 text-base font-semibold text-text">{m.qr_answers_title()}</h2>
		{#if sent.status === 'sent'}
			<p class="text-sm text-text-muted">{m.qr_not_started()}</p>
		{:else}
			{#if sent.status === 'draft'}<p class="mb-4 text-sm text-text-muted">{m.qr_draft_note()}</p>{/if}
			<QuestionAnswers questions={sent.questions} answers={sent.answers} disabled name="answers_view" />
		{/if}
	</section>

	<section aria-labelledby="qr-files" class="card">
		<h2 id="qr-files" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.qr_files_title()}
		</h2>
		{#if sent.files.length === 0}
			<p class="p-4 text-sm text-text-muted">{m.qr_no_files()}</p>
		{:else}
			<ul class="divide-y divide-border">
				{#each sent.files as file (file.id)}
					<li class="flex items-center justify-between gap-4 px-4 py-3 text-sm">
						<a
							class="link"
							href="/fe-api/questionnaire-requests/{sent.id}/files/{file.id}/"
							download={file.filename}
						>
							{file.filename}
						</a>
						<span class="text-text-muted">{formatBytes(file.size)}</span>
					</li>
				{/each}
			</ul>
		{/if}
	</section>
</div>

<ModalFrame bind:open={backOpen} title={m.qr_send_back_title()} description={m.qr_send_back_body()}>
	<form
		method="POST"
		action="?/sendBack"
		class="flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			backBusy = true;
			return async ({ result, update }) => {
				backBusy = false;
				if (result.type === 'success') {
					backOpen = false;
					toast.success(m.qr_sent_back());
				}
				await update();
			};
		})}
	>
		<TextArea name="note" label={m.qr_send_back_note()} required maxlength={2000} />
		<div class="flex justify-end gap-2">
			<button type="button" class="btn-secondary" onclick={() => (backOpen = false)}>{m.cancel()}</button>
			<button type="submit" class="btn-primary" disabled={backBusy}>{m.qr_send_back()}</button>
		</div>
	</form>
</ModalFrame>

<form
	method="POST"
	action="?/revoke"
	class="hidden"
	bind:this={revokeForm}
	{@attach fromAction(
		enhance,
		done(m.qr_revoked(), () => (revokeOpen = false))
	)}
></form>
<ConfirmModal
	bind:open={revokeOpen}
	title={m.qr_revoke_title()}
	body={m.qr_revoke_body()}
	confirmLabel={m.qr_revoke()}
	onconfirm={() => revokeForm?.requestSubmit()}
/>

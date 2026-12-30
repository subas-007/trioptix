<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { asLabel } from '#lib/utils/case.ts';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ResultBadge from '#lib/components/ResultBadge.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import NumberField from '#lib/components/fields/NumberField.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import type { ApiObject, Choice } from '#lib/types.ts';
	import { formatDate } from '#lib/utils/format.ts';

	/**
	 * R3-2: send a questionnaire by link, show the link once, and list what was sent. On a
	 * questionnaire the form is fixed; on a vendor review (the third-party portal) one is chosen.
	 */
	let {
		sent,
		failed = false,
		canSend,
		forms = null,
		defaultEmail = '',
		form
	}: {
		sent: ApiObject[];
		failed?: boolean;
		canSend: boolean;
		/** Vendor reviews: the questionnaires to choose from. */
		forms?: Choice[] | null;
		defaultEmail?: string;
		form: Record<string, unknown> | null | undefined;
	} = $props();

	let busy = $state(false);
	let copied = $state(false);
	const link = $derived(form && typeof form.sentLink === 'string' ? form.sentLink : '');
	const errors = $derived((form?.sendErrors ?? {}) as Record<string, string[] | undefined>);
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

	async function copy() {
		await navigator.clipboard.writeText(link);
		copied = true;
	}
</script>

<section aria-labelledby="qf-sent" class="card">
	<div class="border-b border-border px-4 py-3">
		<h2 id="qf-sent" class="text-base font-semibold text-text">{m.qf_sent_title()}</h2>
		<p class="mt-1 text-sm text-text-muted">{forms ? m.qf_portal_hint() : m.qf_send_hint()}</p>
	</div>

	{#if link}
		<div role="status" class="border-b border-border bg-page p-4">
			<p class="text-sm font-medium text-text">
				{form?.sentEmailed ? m.qf_link_emailed() : m.qf_link_once()}
			</p>
			<div class="mt-2 flex gap-2">
				<input class="input font-mono" readonly value={link} aria-label={m.qf_link_label()} />
				<button type="button" class="btn-secondary" onclick={copy}>{copied ? m.copied() : m.copy()}</button>
			</div>
		</div>
	{/if}

	{#if canSend && (!forms || forms.length)}
		<form
			method="POST"
			action="?/sendForm"
			class="grid grid-cols-1 gap-4 border-b border-border p-4 sm:grid-cols-2"
			{@attach fromAction(enhance, () => () => {
				busy = true;
				copied = false;
				return async ({ result, update }) => {
					busy = false;
					if (result.type === 'success') toast.success(m.qf_sent_done());
					await update();
				};
			})}
		>
			{#if form?.sendError}<div class="sm:col-span-2">
					<ErrorBanner messages={String(form.sendError)} />
				</div>{/if}
			{#if forms}
				<div class="sm:col-span-2">
					<Select
						name="questionnaire"
						label={asLabel(m.model_questionnaire())}
						required
						options={forms}
						value={forms[0]?.value ?? ''}
						errors={errors.questionnaire}
					/>
				</div>
			{/if}
			<TextField
				name="recipient_name"
				label={m.qf_recipient_name()}
				maxlength={200}
				errors={errors.recipient_name}
			/>
			<TextField
				name="recipient_email"
				type="email"
				label={m.qf_recipient_email()}
				hint={m.qf_recipient_email_hint()}
				value={defaultEmail}
				errors={errors.recipient_email}
			/>
			<div class="sm:col-span-2">
				<TextArea name="note" label={m.qf_note()} maxlength={2000} rows={2} errors={errors.note} />
			</div>
			<NumberField name="days" label={m.qf_days()} min={1} max={90} value={14} errors={errors.days} />
			<div class="flex items-end justify-end">
				<button type="submit" class="btn-primary" disabled={busy}>{busy ? m.saving() : m.qf_send()}</button>
			</div>
		</form>
	{:else if canSend}
		<p class="border-b border-border p-4 text-sm text-text-muted">
			{m.qf_none_to_send()} <a class="link" href="/questionnaires">{m.qf_create_one()}</a>
		</p>
	{/if}

	{#if failed}
		<div class="p-4"><ErrorBanner messages={m.load_failed()} /></div>
	{:else if sent.length === 0}
		<EmptyState title={m.qf_sent_empty()} body={forms ? m.qf_portal_hint() : m.qf_send_hint()} />
	{:else}
		<div class="relative overflow-x-auto">
			<table class="w-full text-left text-sm">
				<thead class="border-b border-border bg-page text-text-muted">
					<tr>
						<th scope="col" class="h-10 px-4 font-medium">{m.qf_recipient()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.f_status()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.qf_link()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.ca_result()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.metric_score()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.qf_submitted_at()}</th>
					</tr>
				</thead>
				<tbody>
					{#each sent as row (row.id)}
						<tr class="border-b border-border last:border-0">
							<td class="h-11 px-4">
								<a class="link" href="/questionnaire-requests/{row.id}">
									{row.recipient_name || row.recipient_email || row.title}
								</a>
							</td>
							<td class="h-11 px-4 text-text">{statusLabel[String(row.status)]?.() ?? row.status}</td>
							<td class="h-11 px-4 text-text">{stateLabel[String(row.link_state)]?.() ?? row.link_state}</td>
							<td class="h-11 px-4 text-text">
								{#if row.result}
									<ResultBadge
										result={String(row.result)}
										label={resultLabel[String(row.result)]?.() ?? String(row.result)}
									/>
								{:else}—{/if}
							</td>
							<td class="h-11 px-4 text-text">{row.score ?? '—'}</td>
							<td class="h-11 px-4 text-text">{formatDate(row.submitted_at as string | null)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
</section>

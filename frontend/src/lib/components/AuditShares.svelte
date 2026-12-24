<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import ModalFrame from '#lib/components/Modals/ModalFrame.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import NumberField from '#lib/components/fields/NumberField.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import type { ApiObject } from '#lib/types.ts';
	import { formatDate } from '#lib/utils/format.ts';

	/**
	 * R3-2: the auditor pre-read. Who may change the audit makes a read-only link for an external
	 * auditor (shown once), sees how often it was opened, reads the log, and revokes it.
	 */
	let {
		shares,
		failed = false,
		canShare,
		form
	}: {
		shares: ApiObject[];
		failed?: boolean;
		canShare: boolean;
		form: Record<string, unknown> | null | undefined;
	} = $props();

	let busy = $state(false);
	let copied = $state(false);
	const link = $derived(form && typeof form.shareLink === 'string' ? form.shareLink : '');
	const errors = $derived((form?.shareErrors ?? {}) as Record<string, string[] | undefined>);
	const stateLabel: Record<string, () => string> = {
		open: () => m.qr_state_open(),
		expired: () => m.qr_state_expired(),
		revoked: () => m.qr_state_revoked()
	};

	let logOpen = $state(false);
	let logRows = $state<{ at: string; kind: string; address: string; detail: string }[]>([]);
	let logError = $state<string | null>(null);
	async function showLog(id: string) {
		logRows = [];
		logError = null;
		logOpen = true;
		const res = await fetch(`/fe-api/audit-shares/${id}/accesses/`).catch(() => null);
		if (res?.ok) logRows = await res.json();
		else logError = m.load_failed();
	}

	async function copy() {
		await navigator.clipboard.writeText(link);
		copied = true;
	}
</script>

<section aria-labelledby="share-heading" class="card">
	<div class="border-b border-border px-4 py-3">
		<h2 id="share-heading" class="text-base font-semibold text-text">{m.as_title()}</h2>
		<p class="mt-1 text-sm text-text-muted">{m.as_hint()}</p>
	</div>

	{#if link}
		<div role="status" class="border-b border-border bg-page p-4">
			<p class="text-sm font-medium text-text">
				{form?.shareEmailed ? m.qf_link_emailed() : m.qf_link_once()}
			</p>
			<div class="mt-2 flex gap-2">
				<input class="input font-mono" readonly value={link} aria-label={m.qf_link_label()} />
				<button type="button" class="btn-secondary" onclick={copy}>{copied ? m.copied() : m.copy()}</button>
			</div>
		</div>
	{/if}

	{#if canShare}
		<form
			method="POST"
			action="?/share"
			class="grid grid-cols-1 gap-4 border-b border-border p-4 sm:grid-cols-2"
			{@attach fromAction(enhance, () => () => {
				busy = true;
				copied = false;
				return async ({ result, update }) => {
					busy = false;
					if (result.type === 'success') toast.success(m.as_created());
					await update();
				};
			})}
		>
			{#if form?.shareError}<div class="sm:col-span-2">
					<ErrorBanner messages={String(form.shareError)} />
				</div>{/if}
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
				hint={m.as_email_hint()}
				errors={errors.recipient_email}
			/>
			<div class="sm:col-span-2">
				<TextArea name="note" label={m.qf_note()} maxlength={2000} rows={2} errors={errors.note} />
			</div>
			<Checkbox name="include_evidence" label={m.as_include_evidence()} hint={m.as_include_evidence_hint()} />
			<NumberField name="days" label={m.qf_days()} min={1} max={90} value={14} errors={errors.days} />
			<div class="flex justify-end sm:col-span-2">
				<button type="submit" class="btn-primary" disabled={busy}>{busy ? m.saving() : m.as_create()}</button>
			</div>
		</form>
	{/if}

	{#if failed}
		<div class="p-4"><ErrorBanner messages={m.load_failed()} /></div>
	{:else if shares.length === 0}
		<EmptyState title={m.as_empty()} body={m.as_hint()} />
	{:else}
		<div class="relative overflow-x-auto">
			<table class="w-full text-left text-sm">
				<thead class="border-b border-border bg-page text-text-muted">
					<tr>
						<th scope="col" class="h-10 px-4 font-medium">{m.qf_recipient()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.qf_link()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.qr_expires()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.as_views()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.as_downloads()}</th>
						<th scope="col" class="h-10 px-4 text-right font-medium">
							<span class="sr-only">{m.actions()}</span>
						</th>
					</tr>
				</thead>
				<tbody>
					{#each shares as share (share.id)}
						<tr class="border-b border-border last:border-0">
							<td class="h-11 px-4 text-text">
								{share.recipient_name || share.recipient_email || m.qr_no_recipient()}
								{#if share.include_evidence}<span class="text-text-muted"> · {m.as_with_files()}</span>{/if}
							</td>
							<td class="h-11 px-4 text-text">{stateLabel[String(share.state)]?.() ?? share.state}</td>
							<td class="h-11 px-4 text-text">{formatDate(share.expires_at as string)}</td>
							<td class="h-11 px-4 text-text">{share.views}</td>
							<td class="h-11 px-4 text-text">{share.downloads}</td>
							<td class="h-11 px-4 text-right whitespace-nowrap">
								<button type="button" class="btn-ghost h-8" onclick={() => showLog(String(share.id))}>
									{m.as_log()}
								</button>
								{#if canShare && share.state === 'open'}
									<form
										method="POST"
										action="?/unshare"
										class="inline"
										{@attach fromAction(enhance, () => () => async ({ result, update }) => {
											if (result.type === 'success') toast.success(m.qr_revoked());
											await update();
										})}
									>
										<input type="hidden" name="id" value={share.id} />
										<button
											type="submit"
											class="btn-ghost h-8 text-danger-text hover:text-danger-text"
											aria-label="{m.qr_revoke()} {share.recipient_name || share.recipient_email || ''}"
										>
											{m.qr_revoke()}
										</button>
									</form>
								{/if}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
</section>

<ModalFrame bind:open={logOpen} title={m.as_log_title()} description={m.as_log_body()}>
	{#if logError}
		<ErrorBanner messages={logError} />
	{:else if logRows.length === 0}
		<p class="text-sm text-text-muted">{m.as_log_empty()}</p>
	{:else}
		<ul class="flex flex-col divide-y divide-border text-sm">
			{#each logRows as row, i (i)}
				<li class="flex flex-col gap-0.5 py-2">
					<span class="text-text">
						{row.kind === 'download' ? m.as_log_download({ detail: row.detail }) : m.as_log_view()}
					</span>
					<span class="text-xs text-text-muted">{formatDate(row.at)} · {row.address || '—'}</span>
				</li>
			{/each}
		</ul>
	{/if}
</ModalFrame>

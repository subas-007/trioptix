<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import DeleteConfirmModal from '#lib/components/Modals/DeleteConfirmModal.svelte';
	import AutocompleteSelect from '#lib/components/fields/AutocompleteSelect.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { formatDate } from '#lib/utils/format.ts';

	let { data, form } = $props();
	let creating = $state(false);
	let copied = $state(false);
	let group = $state('');
	let deleting = $state<{ id: string; email: string } | null>(null);
	let deleteOpen = $state(false);
	const errors = $derived(
		(form && 'errors' in form ? form.errors : {}) as Record<string, string[] | undefined>
	);
	const values = $derived(form && 'values' in form ? form.values : undefined);
	const stateLabel: Record<string, string> = {
		pending: m.inv_state_pending(),
		accepted: m.inv_state_accepted(),
		expired: m.inv_state_expired()
	};

	async function copy(link: string) {
		await navigator.clipboard.writeText(link);
		copied = true;
	}
</script>

<div class="flex max-w-5xl flex-col gap-6">
	{#if form && 'link' in form && form.link}
		<section role="status" class="card border-primary p-5">
			<h2 class="text-base font-semibold text-text">{m.inv_link()}</h2>
			<p class="mt-1 text-sm text-text-muted">
				{form.emailed
					? m.inv_created_emailed({ email: String(form.linkEmail) })
					: m.inv_created_manual({ email: String(form.linkEmail) })}
			</p>
			<div class="mt-3 flex gap-2">
				<input class="input font-mono" readonly value={form.link} aria-label={m.inv_link()} />
				<button type="button" class="btn-secondary" onclick={() => copy(String(form.link))}>
					{copied ? m.copied() : m.copy()}
				</button>
			</div>
		</section>
	{/if}
	{#if form && 'error' in form && form.error && !('values' in form)}
		<ErrorBanner messages={String(form.error)} />
	{/if}

	{#if data.canInvite}
		<section aria-labelledby="new-invitation" class="card p-6">
			<h2 id="new-invitation" class="text-base font-semibold text-text">{m.inv_new()}</h2>
			<p class="mt-1 mb-4 text-sm text-text-muted">{m.inv_hint()}</p>
			<form
				method="POST"
				action="?/create"
				novalidate
				class="flex flex-col gap-4"
				{@attach fromAction(enhance, () => () => {
					creating = true;
					copied = false;
					return async ({ result, update }) => {
						creating = false;
						await update();
						if (result.type === 'success') group = '';
					};
				})}
			>
				{#if form && 'values' in form && form.error}<ErrorBanner messages={String(form.error)} />{/if}
				<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
					<TextField
						name="email"
						type="email"
						label={m.email()}
						required
						maxlength={254}
						value={values?.email ?? ''}
						errors={errors.email}
					/>
					<AutocompleteSelect
						name="user_group"
						label={m.f_user_group()}
						required
						bind:value={group}
						endpoint="/fe-api/user-groups/"
						toOption={(o) => ({ value: String(o.id), label: String(o.name) })}
						errors={errors.user_group}
					/>
				</div>
				<div class="flex justify-end">
					<button type="submit" class="btn-primary" disabled={creating}>
						{creating ? m.saving() : m.inv_new()}
					</button>
				</div>
			</form>
		</section>
	{/if}

	<section aria-labelledby="invitation-list" class="card">
		<h2 id="invitation-list" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.inv_title()}
		</h2>
		{#if data.loadError}
			<div class="p-4">
				<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if data.invitations.length === 0}
			<EmptyState title={m.empty_title({ name: m.inv_title().toLowerCase() })} body={m.inv_hint()} />
		{:else}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.email()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_user_group()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.inv_state()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.inv_expires()}</th>
							<th scope="col" class="h-10 px-4 text-right font-medium">
								<span class="sr-only">{m.actions()}</span>
							</th>
						</tr>
					</thead>
					<tbody>
						{#each data.invitations as inv (inv.id)}
							<tr class="border-b border-border last:border-0">
								<td class="px-4 py-2 font-medium text-text">{inv.email}</td>
								<td class="px-4 py-2 text-text">{inv.user_group.str}</td>
								<td class="px-4 py-2">
									<StatusBadge value={inv.state} label={stateLabel[inv.state] ?? inv.state} />
								</td>
								<td class="px-4 py-2 text-text">
									{inv.state === 'accepted' && inv.accepted_at ? '—' : formatDate(inv.expires_at)}
								</td>
								<td class="px-4 py-2">
									<div class="flex justify-end gap-1">
										{#if inv.state !== 'accepted' && data.canInvite}
											<form
												method="POST"
												action="?/resend"
												{@attach fromAction(enhance, () => () => {
													copied = false;
													return async ({ update }) => update();
												})}
											>
												<input type="hidden" name="id" value={inv.id} />
												<button
													type="submit"
													class="btn-ghost h-8"
													aria-label="{m.inv_resend()}: {inv.email}"
												>
													{m.inv_resend()}
												</button>
											</form>
										{/if}
										{#if inv.state !== 'accepted'}
											<button
												type="button"
												class="btn-ghost h-8 text-danger-text hover:text-danger-text"
												aria-label="{m.inv_revoke()}: {inv.email}"
												onclick={() => {
													deleting = { id: inv.id, email: inv.email };
													deleteOpen = true;
												}}
											>
												{m.inv_revoke()}
											</button>
										{/if}
									</div>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
	</section>
</div>

{#if deleting}
	<DeleteConfirmModal
		bind:open={deleteOpen}
		endpoint="iam/invitations"
		id={deleting.id}
		name={deleting.email}
		action="?/delete"
		withCascade={false}
		title={m.inv_revoke_title({ email: deleting.email })}
		body={m.inv_revoke_body()}
		confirmLabel={m.inv_revoke()}
		doneText={m.inv_revoked()}
	/>
{/if}

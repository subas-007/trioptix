<script lang="ts">
	import { tick } from 'svelte';
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import ModalFrame from '#lib/components/Modals/ModalFrame.svelte';
	import RecoveryCodes from '#lib/components/RecoveryCodes.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { formatDate } from '#lib/utils/format.ts';
	import { createCredential, webauthnAvailable } from '#lib/utils/webauthn.ts';

	/** R3-1: the signed-in person's second factors (authenticator app, security keys, recovery codes). */
	let { data, form } = $props();
	const status = $derived(data.status);
	const hasFactor = $derived(Boolean(status && (status.totp || status.security_keys.length)));
	const app = $derived(form && 'app' in form ? form.app : null);
	const codes = $derived(form && 'codes' in form && form.codes?.length ? form.codes : null);
	const keyErrors = $derived(
		(form && 'keyErrors' in form ? form.keyErrors : {}) as Record<string, string[] | undefined>
	);

	let busy = $state(false);
	const submit = () => () => {
		busy = true;
		return async ({ update }: { update: (o?: { reset?: boolean }) => Promise<void> }) => {
			busy = false;
			await update({ reset: false });
		};
	};

	// One dialog asks for the password before a removal or new codes.
	let askOpen = $state(false);
	let askAction = $state('');
	let askTitle = $state('');
	let askBody = $state('');
	let askId = $state('');
	let askBusy = $state(false);
	let askError = $state<string | null>(null);
	function ask(action: string, title: string, body: string, id = '') {
		askAction = action;
		askTitle = title;
		askBody = body;
		askId = id;
		askError = null;
		askOpen = true;
	}

	// A security key: options from the API, the browser asks for the key, the answer is posted.
	let keyName = $state('');
	let keyBusy = $state(false);
	let keyForm = $state<HTMLFormElement | null>(null);
	let credential = $state('');
	let keyFailed = $state<string | null>(null);
	const canUseKeys = $derived(typeof window === 'undefined' ? true : webauthnAvailable());
	async function addKey() {
		keyFailed = null;
		if (!keyName.trim()) {
			keyForm?.requestSubmit();
			return;
		}
		keyBusy = true;
		try {
			const res = await fetch('/fe-api/iam/two-factor/security-keys/options/', { method: 'POST' });
			if (!res.ok) throw new Error('options');
			const { options } = (await res.json()) as { options: Record<string, unknown> };
			credential = JSON.stringify(await createCredential(options));
		} catch {
			keyBusy = false;
			keyFailed = m.tf_key_failed();
			return;
		}
		// The hidden field must hold the answer before the form is sent.
		await tick();
		keyForm?.requestSubmit();
	}
</script>

<div class="flex max-w-4xl flex-col gap-6">
	{#if data.loadError || !status}
		<ErrorBanner
			messages={data.loadError ?? m.load_failed()}
			onretry={() => goto(page.url.href, { refreshAll: true })}
		/>
	{:else}
		{#if codes}
			<section role="status" class="card border-primary p-5">
				<h2 class="mb-3 text-base font-semibold text-text">
					{form && 'added' in form && form.added === 'codes' ? m.tf_codes_new_done() : m.tf_added()}
				</h2>
				<RecoveryCodes {codes} />
			</section>
		{/if}

		<p class="text-sm text-text-muted">{status.required ? m.tf_required_note() : m.tf_optional_note()}</p>

		<section aria-labelledby="tf-app" class="card p-6">
			<div class="flex flex-wrap items-start justify-between gap-4">
				<div>
					<h2 id="tf-app" class="text-base font-semibold text-text">{m.tf_app_title()}</h2>
					<p class="mt-1 text-sm text-text-muted">{status.totp ? m.tf_app_on() : m.tf_app_hint()}</p>
				</div>
				{#if status.totp}
					<button
						type="button"
						class="btn-secondary"
						onclick={() => ask('?/removeApp', m.tf_app_remove_title(), m.tf_app_remove_body())}
					>
						{m.tf_remove()}
					</button>
				{:else if !app}
					<form method="POST" action="?/startApp" {@attach fromAction(enhance, submit)}>
						<button type="submit" class="btn-primary" disabled={busy}>{m.tf_app_set_up()}</button>
					</form>
				{/if}
			</div>
			{#if form && 'actionError' in form && form.actionError}
				<div class="mt-4"><ErrorBanner messages={String(form.actionError)} /></div>
			{/if}
			{#if app && !status.totp}
				<div class="mt-6 flex flex-col gap-6 sm:flex-row sm:items-start">
					<div class="flex flex-col items-center gap-3">
						<img src={app.qr} alt={m.tf_qr_alt()} class="size-44 rounded-md bg-white p-2" />
						<p class="text-center text-xs text-text-muted">
							{m.tf_secret_label()} <code class="font-mono text-text select-all">{app.secret}</code>
						</p>
					</div>
					<form
						method="POST"
						action="?/confirmApp"
						class="flex flex-1 flex-col gap-4"
						{@attach fromAction(enhance, submit)}
					>
						<p class="text-sm text-text-muted">{m.tf_enroll_subtitle()}</p>
						<input type="hidden" name="secret" value={app.secret} />
						<input type="hidden" name="qr" value={app.qr} />
						<TextField
							name="code"
							label={m.tf_code_label()}
							autocomplete="one-time-code"
							inputmode="numeric"
							required
							errors={form && 'codeError' in form && form.codeError ? [String(form.codeError)] : undefined}
						/>
						<div class="flex justify-end">
							<button type="submit" class="btn-primary" disabled={busy}>{m.tf_enroll_confirm()}</button>
						</div>
					</form>
				</div>
			{/if}
		</section>

		<section aria-labelledby="tf-keys" class="card">
			<div class="border-b border-border px-4 py-3">
				<h2 id="tf-keys" class="text-base font-semibold text-text">{m.tf_keys_title()}</h2>
				<p class="mt-1 text-sm text-text-muted">{m.tf_keys_hint()}</p>
			</div>
			{#if status.security_keys.length === 0}
				<EmptyState title={m.tf_keys_empty()} body={m.tf_keys_hint()} />
			{:else}
				<div class="relative overflow-x-auto">
					<table class="w-full text-left text-sm">
						<thead class="border-b border-border bg-page text-text-muted">
							<tr>
								<th scope="col" class="h-10 px-4 font-medium">{m.tf_key_name()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.f_created_at()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.token_last_used()}</th>
								<th scope="col" class="h-10 px-4 text-right font-medium">
									<span class="sr-only">{m.actions()}</span>
								</th>
							</tr>
						</thead>
						<tbody>
							{#each status.security_keys as key (key.id)}
								<tr class="border-b border-border last:border-0">
									<td class="h-11 px-4 text-text">{key.name}</td>
									<td class="h-11 px-4 text-text">{formatDate(key.created_at)}</td>
									<td class="h-11 px-4 text-text">{formatDate(key.last_used_at)}</td>
									<td class="h-11 px-4 text-right">
										<button
											type="button"
											class="btn-ghost h-8 text-danger-text hover:text-danger-text"
											aria-label="{m.tf_remove()} {key.name}"
											onclick={() =>
												ask(
													'?/removeKey',
													m.tf_key_remove_title({ name: key.name }),
													m.tf_key_remove_body(),
													key.id
												)}
										>
											{m.tf_remove()}
										</button>
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
			{/if}
			<form
				method="POST"
				action="?/addKey"
				bind:this={keyForm}
				class="grid grid-cols-1 items-start gap-4 border-t border-border p-4 sm:grid-cols-[1fr_auto]"
				{@attach fromAction(enhance, () => () => {
					return async ({ result, update }) => {
						keyBusy = false;
						credential = '';
						if (result.type === 'success') keyName = '';
						await update({ reset: false });
					};
				})}
			>
				{#if keyFailed || (form && 'keyError' in form && form.keyError)}
					<div class="sm:col-span-2">
						<ErrorBanner messages={keyFailed ?? String(form && 'keyError' in form ? form.keyError : '')} />
					</div>
				{/if}
				{#if !canUseKeys}<p class="hint sm:col-span-2">{m.tf_keys_unsupported()}</p>{/if}
				<input type="hidden" name="credential" value={credential} />
				<TextField
					name="name"
					label={m.tf_key_name()}
					required
					maxlength={100}
					bind:value={keyName}
					errors={keyErrors.name}
				/>
				<button
					type="button"
					class="btn-secondary sm:mt-6"
					disabled={keyBusy || !canUseKeys}
					onclick={addKey}
				>
					{keyBusy ? m.saving() : m.tf_key_add()}
				</button>
			</form>
		</section>

		{#if hasFactor}
			<section aria-labelledby="tf-codes" class="card p-6">
				<div class="flex flex-wrap items-start justify-between gap-4">
					<div>
						<h2 id="tf-codes" class="text-base font-semibold text-text">{m.tf_codes_title()}</h2>
						<p class="mt-1 text-sm text-text-muted">
							{m.tf_codes_left({ count: status.recovery_codes_left })}
						</p>
					</div>
					<button
						type="button"
						class="btn-secondary"
						onclick={() => ask('?/newCodes', m.tf_codes_new_title(), m.tf_codes_new_body())}
					>
						{m.tf_codes_new()}
					</button>
				</div>
			</section>
		{/if}
	{/if}
</div>

<ModalFrame bind:open={askOpen} title={askTitle} description={askBody}>
	<form
		method="POST"
		action={askAction}
		class="flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			askBusy = true;
			askError = null;
			return async ({ result, update }) => {
				askBusy = false;
				if (result.type === 'failure') {
					const body = result.data as Record<string, unknown> | undefined;
					askError = String(body?.passwordError ?? m.error_403_body());
					return;
				}
				askOpen = false;
				if (result.type === 'success' && (result.data as Record<string, unknown> | undefined)?.removed) {
					toast.success(m.tf_removed());
				}
				await update();
			};
		})}
	>
		{#if askId}<input type="hidden" name="id" value={askId} />{/if}
		<TextField
			name="password"
			type="password"
			label={m.tf_password_label()}
			autocomplete="current-password"
			required
			errors={askError ? [askError] : undefined}
		/>
		<div class="flex justify-end gap-2">
			<button type="button" class="btn-secondary" onclick={() => (askOpen = false)}>{m.cancel()}</button>
			<button type="submit" class="btn-primary" disabled={askBusy}>
				{askBusy ? m.saving() : m.tf_confirm()}
			</button>
		</div>
	</form>
</ModalFrame>

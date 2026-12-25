<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import DeleteConfirmModal from '#lib/components/Modals/DeleteConfirmModal.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { formatDate } from '#lib/utils/format.ts';

	/** R3-1: sign-in settings for administrators: policy, OpenID Connect, SAML, SCIM tokens. */
	let { data, form } = $props();
	const s = $derived(data.settings);
	const errors = $derived(
		(form && 'errors' in form ? form.errors : {}) as Record<string, string[] | undefined>
	);
	const tokenErrors = $derived(
		(form && 'tokenErrors' in form ? form.tokenErrors : {}) as Record<string, string[] | undefined>
	);
	const none = { value: '', label: m.si_none() };

	let saving = $state(false);
	let creating = $state(false);
	let copied = $state<string | null>(null);
	let revoking = $state<{ id: string; name: string } | null>(null);
	let revokeOpen = $state(false);

	async function copy(text: string) {
		await navigator.clipboard.writeText(text);
		copied = text;
	}
</script>

{#snippet readOnly(label: string, value: string)}
	<div>
		<p class="text-sm font-medium text-text">{label}</p>
		<div class="mt-1 flex gap-2">
			<input class="input font-mono" readonly {value} aria-label={label} />
			<button type="button" class="btn-secondary" onclick={() => copy(value)}>
				{copied === value ? m.copied() : m.copy()}
			</button>
		</div>
	</div>
{/snippet}

<div class="flex max-w-4xl flex-col gap-6">
	{#if data.loadError || !s}
		<ErrorBanner
			messages={data.loadError ?? m.load_failed()}
			onretry={() => goto(page.url.href, { refreshAll: true })}
		/>
	{:else}
		<form
			method="POST"
			action="?/save"
			novalidate
			class="flex flex-col gap-6"
			{@attach fromAction(enhance, () => () => {
				saving = true;
				return async ({ result, update }) => {
					saving = false;
					if (result.type === 'success') toast.success(m.settings_saved());
					await update({ reset: false });
				};
			})}
		>
			{#if form && 'error' in form && form.error}<ErrorBanner messages={String(form.error)} />{/if}

			<section aria-labelledby="si-policy" class="card flex flex-col gap-4 p-6">
				<h2 id="si-policy" class="text-base font-semibold text-text">{m.si_policy_title()}</h2>
				<Checkbox
					name="require_two_factor"
					label={m.si_require_two_factor()}
					hint={m.si_require_two_factor_hint()}
					checked={s.require_two_factor}
					errors={errors.require_two_factor}
				/>
				<Select
					name="password_sign_in"
					label={m.si_password_sign_in()}
					hint={m.si_password_sign_in_hint()}
					value={s.password_sign_in}
					options={[
						{ value: 'everyone', label: m.si_password_everyone() },
						{ value: 'administrators', label: m.si_password_admins() }
					]}
					errors={errors.password_sign_in}
				/>
			</section>

			<section aria-labelledby="si-oidc" class="card flex flex-col gap-4 p-6">
				<div>
					<h2 id="si-oidc" class="text-base font-semibold text-text">{m.si_oidc_title()}</h2>
					<p class="mt-1 text-sm text-text-muted">{m.si_oidc_hint()}</p>
				</div>
				<Checkbox
					name="oidc_enabled"
					label={m.si_enabled()}
					checked={s.oidc_enabled}
					errors={errors.oidc_enabled}
				/>
				{@render readOnly(m.si_redirect_uri(), s.oidc_redirect_uri)}
				<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
					<TextField
						name="oidc_label"
						label={m.si_button_label()}
						maxlength={60}
						value={s.oidc_label}
						errors={errors.oidc_label}
					/>
					<TextField
						name="oidc_issuer"
						label={m.si_oidc_issuer()}
						placeholder="https://"
						value={s.oidc_issuer}
						errors={errors.oidc_issuer}
					/>
					<TextField
						name="oidc_client_id"
						label={m.si_oidc_client_id()}
						value={s.oidc_client_id}
						errors={errors.oidc_client_id}
					/>
					<TextField
						name="oidc_client_secret"
						type="password"
						label={m.si_oidc_client_secret()}
						autocomplete="off"
						hint={s.oidc_secret_set ? m.si_secret_kept({ masked: s.oidc_secret_set }) : undefined}
						errors={errors.oidc_client_secret}
					/>
					<TextField
						name="oidc_scopes"
						label={m.si_oidc_scopes()}
						value={s.oidc_scopes}
						errors={errors.oidc_scopes}
					/>
				</div>
			</section>

			<section aria-labelledby="si-saml" class="card flex flex-col gap-4 p-6">
				<div>
					<h2 id="si-saml" class="text-base font-semibold text-text">{m.si_saml_title()}</h2>
					<p class="mt-1 text-sm text-text-muted">{m.si_saml_hint()}</p>
				</div>
				<Checkbox
					name="saml_enabled"
					label={m.si_enabled()}
					checked={s.saml_enabled}
					errors={errors.saml_enabled}
				/>
				{@render readOnly(m.si_saml_entity_id(), s.saml_entity_id)}
				{@render readOnly(m.si_saml_acs(), s.saml_acs_url)}
				{@render readOnly(m.si_saml_metadata(), s.saml_entity_id)}
				<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
					<TextField
						name="saml_label"
						label={m.si_button_label()}
						maxlength={60}
						value={s.saml_label}
						errors={errors.saml_label}
					/>
					<TextField
						name="saml_idp_entity_id"
						label={m.si_saml_idp_entity_id()}
						value={s.saml_idp_entity_id}
						errors={errors.saml_idp_entity_id}
					/>
					<TextField
						name="saml_idp_sso_url"
						label={m.si_saml_idp_sso_url()}
						placeholder="https://"
						value={s.saml_idp_sso_url}
						errors={errors.saml_idp_sso_url}
					/>
					<TextField
						name="saml_email_attribute"
						label={m.si_saml_email_attribute()}
						hint={m.si_saml_email_attribute_hint()}
						value={s.saml_email_attribute}
						errors={errors.saml_email_attribute}
					/>
				</div>
				<TextArea
					name="saml_idp_certificate"
					label={m.si_saml_certificate()}
					hint={m.si_saml_certificate_hint()}
					value={s.saml_idp_certificate}
					errors={errors.saml_idp_certificate}
				/>
			</section>

			<section aria-labelledby="si-accounts" class="card flex flex-col gap-4 p-6">
				<h2 id="si-accounts" class="text-base font-semibold text-text">{m.si_accounts_title()}</h2>
				<Checkbox
					name="sso_create_users"
					label={m.si_create_users()}
					hint={m.si_create_users_hint()}
					checked={s.sso_create_users}
					errors={errors.sso_create_users}
				/>
				<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
					<Select
						name="sso_default_group"
						label={m.si_default_group()}
						hint={m.si_default_group_hint()}
						value={s.sso_default_group ?? ''}
						options={[none, ...data.groups]}
						errors={errors.sso_default_group}
					/>
					<Select
						name="scim_team_folder"
						label={m.si_team_folder()}
						hint={m.si_team_folder_hint()}
						value={s.scim_team_folder ?? ''}
						options={[none, ...data.folders]}
						errors={errors.scim_team_folder}
					/>
				</div>
			</section>

			<div class="flex justify-end">
				<button type="submit" class="btn-primary" disabled={saving}>{saving ? m.saving() : m.save()}</button>
			</div>
		</form>

		{#if form && 'secret' in form && form.secret}
			<section role="status" class="card border-primary p-5">
				<h2 class="text-base font-semibold text-text">{form.secretName}</h2>
				<p class="mt-1 text-sm text-text-muted">{m.token_created()}</p>
				<div class="mt-3 flex gap-2">
					<input class="input font-mono" readonly value={form.secret} aria-label={m.token_secret()} />
					<button type="button" class="btn-secondary" onclick={() => copy(String(form.secret))}>
						{copied === form.secret ? m.copied() : m.copy()}
					</button>
				</div>
			</section>
		{/if}

		<section aria-labelledby="si-scim" class="card">
			<div class="flex flex-col gap-4 border-b border-border p-4">
				<div>
					<h2 id="si-scim" class="text-base font-semibold text-text">{m.si_scim_title()}</h2>
					<p class="mt-1 text-sm text-text-muted">{m.si_scim_hint()}</p>
				</div>
				{@render readOnly(m.si_scim_url(), data.scimUrl)}
				<form
					method="POST"
					action="?/createToken"
					class="grid grid-cols-1 items-start gap-4 sm:grid-cols-[1fr_auto]"
					{@attach fromAction(enhance, () => () => {
						creating = true;
						copied = null;
						return async ({ update }) => {
							creating = false;
							await update();
						};
					})}
				>
					{#if form && 'tokenError' in form && form.tokenError}<div class="sm:col-span-2">
							<ErrorBanner messages={String(form.tokenError)} />
						</div>{/if}
					<TextField name="name" label={m.token_name()} required maxlength={100} errors={tokenErrors.name} />
					<button type="submit" class="btn-primary sm:mt-6" disabled={creating}>
						{creating ? m.saving() : m.token_new()}
					</button>
				</form>
			</div>
			{#if data.tokens.length === 0}
				<EmptyState title={m.si_scim_empty()} body={m.si_scim_hint()} />
			{:else}
				<div class="relative overflow-x-auto">
					<table class="w-full text-left text-sm">
						<thead class="border-b border-border bg-page text-text-muted">
							<tr>
								<th scope="col" class="h-10 px-4 font-medium">{m.token_name()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.f_created_at()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.si_created_by()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.token_last_used()}</th>
								<th scope="col" class="h-10 px-4 text-right font-medium">
									<span class="sr-only">{m.actions()}</span>
								</th>
							</tr>
						</thead>
						<tbody>
							{#each data.tokens as token (token.id)}
								<tr class="border-b border-border last:border-0">
									<td class="h-11 px-4 text-text">{token.name}</td>
									<td class="h-11 px-4 text-text">{formatDate(token.created_at)}</td>
									<td class="h-11 px-4 text-text">{token.created_by ?? '—'}</td>
									<td class="h-11 px-4 text-text">{formatDate(token.last_used_at)}</td>
									<td class="h-11 px-4 text-right">
										<button
											type="button"
											class="btn-ghost h-8 text-danger-text hover:text-danger-text"
											aria-label="{m.token_revoke()} {token.name}"
											onclick={() => {
												revoking = { id: token.id, name: token.name };
												revokeOpen = true;
											}}
										>
											{m.token_revoke()}
										</button>
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
			{/if}
		</section>
	{/if}
</div>

{#if revoking}
	<DeleteConfirmModal
		bind:open={revokeOpen}
		endpoint="iam/scim-tokens"
		id={revoking.id}
		name={revoking.name}
		action="?/revoke"
		withCascade={false}
		title={m.token_revoke_title({ name: revoking.name })}
		body={m.si_scim_revoke_body()}
		confirmLabel={m.token_revoke()}
		doneText={m.token_revoked()}
	/>
{/if}

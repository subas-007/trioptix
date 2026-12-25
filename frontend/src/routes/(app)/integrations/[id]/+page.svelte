<script lang="ts">
	import { untrack } from 'svelte';
	import { fromAction } from 'svelte/attachments';
	import CloudDownload from '@lucide/svelte/icons/cloud-download';
	import Eye from '@lucide/svelte/icons/eye';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import Play from '@lucide/svelte/icons/play';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash from '@lucide/svelte/icons/trash-2';
	import { enhance } from '$app/forms';
	import { beforeNavigate, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import FieldMapper from '#lib/components/integrations/FieldMapper.svelte';
	import Troubleshooter from '#lib/components/integrations/Troubleshooter.svelte';
	import { formatDate } from '#lib/utils/format.ts';
	import {
		AUTH_TYPES,
		connectionStatus,
		draftOf,
		payloadOf,
		POLLING,
		secretKeyOf,
		type Draft,
		type ImportResult,
		type TestReport,
		type TicketCheck
	} from '#lib/utils/integrations.ts';

	/**
	 * One connection (release 2, request 4): its settings and secrets, the field mapping, and the live
	 * troubleshooter. A dry run uses the form as it is now, saved or not; an import uses what is saved.
	 */
	let { data, form } = $props();

	const conn = $derived(data.connection);
	let draft = $state<Draft>(untrack(() => draftOf(data.connection)));
	let saved = $state(
		untrack(() => JSON.stringify(payloadOf(draftOf(data.connection), data.connection.kind)))
	);
	$effect(() => {
		void data.connection;
		untrack(() => {
			draft = draftOf(data.connection);
			saved = JSON.stringify(payloadOf(draft, data.connection.kind));
		});
	});
	const payload = $derived(JSON.stringify(payloadOf(draft, conn.kind)));
	const dirty = $derived(payload !== saved);
	const disabled = $derived(!data.canChange);
	const fieldErrors = $derived((form?.fieldErrors ?? {}) as Record<string, string[]>);
	const errors = $derived((form?.errors ?? null) as string[] | null);

	let submitting = $state(false);
	let testing = $state(false);
	let importing = $state(false);
	let report = $state<TestReport | null>(null);
	/** R3-4: a ticket connection is checked, not dry-run: it has no records to map. */
	const isTicket = $derived(conn.kind !== 'import');
	let check = $state<TicketCheck | null>(null);
	const KIND_LABEL: Record<string, () => string> = {
		jira: () => m.ih_kind_jira(),
		servicenow: () => m.ih_kind_servicenow()
	};
	let imported = $state<ImportResult | null>(null);
	let actionError = $state<string[] | null>(null);
	let reveal = $state<Record<string, boolean>>({});

	beforeNavigate((nav) => {
		if (dirty && !submitting && !confirm(m.fc_leave_unsaved())) nav.cancel();
	});
	$effect(() => {
		if (page.url.searchParams.get('created')) untrack(() => toast.success(m.ih_created()));
	});

	const AUTH_LABEL: Record<string, () => string> = {
		none: () => m.ih_auth_none(),
		bearer: () => m.ih_auth_bearer(),
		api_key: () => m.ih_auth_api_key(),
		basic: () => m.ih_auth_basic(),
		oauth2: () => m.ih_auth_oauth2()
	};
	const POLL_LABEL = (min: number) =>
		min === 0
			? m.ih_poll_manual()
			: min < 60
				? m.ih_poll_minutes({ n: min })
				: min < 1440
					? m.ih_poll_hours({ n: min / 60 })
					: m.ih_poll_daily();
	let polling = $state(untrack(() => String(data.connection.polling_minutes)));
	$effect(() => {
		draft.polling_minutes = Number(polling);
	});
	$effect(() => {
		void data.connection;
		untrack(() => (polling = String(data.connection.polling_minutes)));
	});
	const STATUS_LABEL = {
		ok: () => m.ih_status_ok(),
		failing: () => m.ih_status_failing(),
		untested: () => m.ih_status_untested(),
		disabled: () => m.ih_status_disabled()
	};
	const status = $derived(connectionStatus(conn));
	const authSecret = $derived(secretKeyOf(draft.auth_type));

	async function call(path: string, body: unknown): Promise<{ ok: boolean; status: number; json: unknown }> {
		const res = await fetch(`/fe-api/integrations/connections/${conn.id}/${path}/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
			body: JSON.stringify(body)
		});
		let json: unknown = null;
		try {
			json = await res.json();
		} catch {
			/* no body */
		}
		return { ok: res.ok, status: res.status, json };
	}

	function messagesOf(json: unknown): string[] {
		if (json && typeof json === 'object') {
			const detail = (json as Record<string, unknown>).detail;
			if (typeof detail === 'string') return [detail];
			return Object.values(json as Record<string, unknown>)
				.flat()
				.filter((v): v is string => typeof v === 'string');
		}
		return [m.non_field_error()];
	}

	async function runTest() {
		testing = true;
		actionError = null;
		try {
			const res = await call('test', { config: dirty ? payloadOf(draft, conn.kind) : {} });
			if (res.ok) {
				if (isTicket) check = res.json as TicketCheck;
				else report = res.json as TestReport;
				if (!dirty) await invalidateAll();
			} else actionError = messagesOf(res.json);
		} catch {
			actionError = [m.server_unreachable()];
		} finally {
			testing = false;
		}
	}

	async function runImport() {
		importing = true;
		actionError = null;
		try {
			const res = await call('import', {});
			if (res.ok) {
				imported = res.json as ImportResult;
				toast.success(m.ih_import_done({ created: imported.created, updated: imported.updated }));
				await invalidateAll();
			} else {
				const body = res.json as { detail?: string; diagnostics?: TestReport['diagnostics'] } | null;
				actionError = body?.detail
					? [
							body.detail,
							...(body.diagnostics ?? []).filter((d) => d.level === 'error').map((d) => d.message)
						]
					: messagesOf(res.json);
			}
		} catch {
			actionError = [m.server_unreachable()];
		} finally {
			importing = false;
		}
	}

	function addHeader() {
		draft.headers = [...draft.headers, { name: '', value: '', secret: false }];
	}
	function removeHeader(i: number) {
		const h = draft.headers[i];
		if (h?.secret && h.name) draft.secrets[`header:${h.name}`] = null;
		draft.headers = draft.headers.filter((_, j) => j !== i);
	}
	function clearSecret(key: string) {
		draft.secrets[key] = null;
	}
	/** Typed: set it; emptied again: keep what is saved. */
	function setSecret(key: string, value: string) {
		if (value) draft.secrets[key] = value;
		else delete draft.secrets[key];
	}
	const SECRET_LABEL: Record<string, () => string> = {
		token: () => m.ih_token(),
		api_key: () => m.ih_api_key(),
		password: () => m.ih_password(),
		client_secret: () => m.ih_client_secret()
	};

	const onDelete: NonNullable<Parameters<typeof enhance>[1]> = ({ cancel }) => {
		if (!confirm(m.delete_title({ name: conn.name }))) {
			cancel();
			return;
		}
		submitting = true;
		return async ({ update }) => {
			await update();
			submitting = false;
		};
	};

	const submit: NonNullable<Parameters<typeof enhance>[1]> = () => {
		submitting = true;
		return async ({ result, update }) => {
			await update({ reset: false });
			submitting = false;
			if (result.type === 'success') toast.success(m.ih_saved());
		};
	};
</script>

{#snippet secretInput(key: string, label: string, hint?: string)}
	{const savedMask = $derived(conn.secrets_set[key])}
	{const cleared = $derived(draft.secrets[key] === null)}
	{const id = $derived(`secret-${key.replace(/[^a-z0-9]/gi, '-')}`)}
	<div>
		<label class="label" for={id}>{label}</label>
		<div class="flex gap-2">
			<input
				{id}
				class="input font-mono"
				type={reveal[key] ? 'text' : 'password'}
				autocomplete="new-password"
				placeholder={cleared
					? m.ih_secret_cleared()
					: savedMask
						? m.ih_secret_saved({ mask: savedMask })
						: m.ih_secret_none()}
				value={draft.secrets[key] ?? ''}
				oninput={(e) => setSecret(key, e.currentTarget.value)}
				aria-describedby="{id}-hint"
				{disabled}
			/>
			<button
				type="button"
				class="btn-ghost h-10"
				aria-label={reveal[key] ? m.ih_hide_secret({ label }) : m.ih_show_secret({ label })}
				title={reveal[key] ? m.ih_hide_secret({ label }) : m.ih_show_secret({ label })}
				aria-pressed={Boolean(reveal[key])}
				onclick={() => (reveal[key] = !reveal[key])}
			>
				{#if reveal[key]}<EyeOff aria-hidden="true" class="size-4" />{:else}<Eye
						aria-hidden="true"
						class="size-4"
					/>{/if}
			</button>
			{#if savedMask && !cleared}
				<button type="button" class="btn-secondary" {disabled} onclick={() => clearSecret(key)}>
					{m.ih_clear()}<span class="sr-only"> {label}</span>
				</button>
			{/if}
		</div>
		<p id="{id}-hint" class="hint">{hint ?? m.ih_secret_hint()}</p>
	</div>
{/snippet}

<div class="flex max-w-6xl flex-col gap-4">
	<section class="card flex flex-wrap items-center gap-4 p-4" aria-label={m.ih_summary()}>
		<div class="min-w-56 flex-1">
			<p class="text-sm text-text-muted">
				{isTicket
					? m.ih_kind_tickets({ system: KIND_LABEL[conn.kind]!() })
					: `${data.moduleLabel} → ${conn.target_folder.str}`}
			</p>
			<p class="mt-1 flex flex-wrap items-center gap-2 text-sm text-text">
				<StatusBadge value={status} label={STATUS_LABEL[status]()} />
				{#if conn.last_test}
					<span class="text-text-muted">{m.ih_last_test({ when: formatDate(conn.last_test.at) })}</span>
				{/if}
				{#if conn.last_import}
					<span class="text-text-muted">
						· {m.ih_last_import_short({
							when: formatDate(conn.last_import.at),
							created: conn.last_import.created,
							updated: conn.last_import.updated
						})}
					</span>
				{/if}
			</p>
		</div>
		<button
			type="button"
			class="btn-secondary"
			disabled={testing}
			onclick={runTest}
			data-testid="test-connection"
		>
			<Play aria-hidden="true" class="size-4" />
			{testing ? m.ih_testing() : isTicket ? m.ih_check() : m.ih_test()}
		</button>
		{#if data.canChange && !isTicket}
			<button
				type="button"
				class="btn-primary"
				disabled={importing || dirty || !conn.enabled || !conn.mapping.length}
				title={dirty
					? m.ih_save_before_import()
					: !conn.mapping.length
						? m.ih_map_before_import()
						: undefined}
				onclick={runImport}
			>
				<CloudDownload aria-hidden="true" class="size-4" />
				{importing ? m.ih_importing() : m.ih_import_now()}
			</button>
		{/if}
	</section>

	{#if errors}<ErrorBanner messages={errors} />{/if}
	{#if actionError}<ErrorBanner messages={actionError} />{/if}

	{#if imported}
		<section class="card p-4" aria-labelledby="ih-import-heading" data-testid="import-result">
			<h2 id="ih-import-heading" class="text-base font-semibold text-text">{m.ih_import_result()}</h2>
			<p class="mt-1 text-sm text-text">
				{m.ih_import_counts({
					total: imported.total,
					created: imported.created,
					updated: imported.updated,
					failed: imported.failed
				})}
			</p>
			{#if imported.skipped}<p class="hint">
					{m.ih_import_skipped({ count: imported.skipped, max: data.maxRecords })}
				</p>{/if}
			{#if imported.errors.length}
				<ul class="mt-2 flex flex-col gap-1 text-sm">
					{#each imported.errors as e (e.row)}
						<li class="text-danger-text">
							{m.ih_import_row({ row: e.row })}{e.key ? ` (${String(e.key)})` : ''}: {JSON.stringify(
								e.errors
							)}
						</li>
					{/each}
				</ul>
			{/if}
		</section>
	{/if}

	<div class="grid items-start gap-4 xl:grid-cols-2">
		<section class="card" aria-labelledby="ih-config-heading">
			<h2 id="ih-config-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
				{m.ih_config()}
			</h2>
			<div class="flex flex-col gap-4 p-4">
				<TextField
					name="name"
					label={m.f_name()}
					required
					bind:value={draft.name}
					errors={fieldErrors.name}
					{disabled}
				/>
				<Checkbox
					name="enabled"
					label={m.ih_enabled()}
					hint={m.ih_enabled_hint()}
					bind:checked={draft.enabled}
				/>
				<div class={['grid gap-4', !isTicket && 'sm:grid-cols-[8rem_1fr]']}>
					{#if !isTicket}<Select
							name="method"
							label={m.ih_method()}
							bind:value={draft.method}
							options={[
								{ value: 'GET', label: 'GET' },
								{ value: 'POST', label: 'POST' }
							]}
						/>{/if}
					<TextField
						name="base_url"
						type="url"
						class="font-mono"
						label={m.ih_base_url()}
						required
						hint={isTicket ? m.ih_ticket_url_hint() : m.ih_base_url_hint()}
						bind:value={draft.base_url}
						errors={fieldErrors.base_url}
						{disabled}
					/>
				</div>
				{#if isTicket}
					<fieldset class="flex flex-col gap-4 rounded-md border border-border p-4">
						<legend class="px-1 text-sm font-semibold text-text">{m.ih_ticket_settings()}</legend>
						{#if conn.kind === 'jira'}
							<div class="grid gap-4 sm:grid-cols-2">
								<TextField
									name="project_key"
									class="font-mono"
									label={m.ih_project_key()}
									required
									hint={m.ih_project_key_hint()}
									placeholder="SEC"
									bind:value={draft.ticket.project_key}
									{disabled}
								/>
								<TextField
									name="issue_type"
									label={m.ih_issue_type()}
									hint={m.ih_issue_type_hint()}
									bind:value={draft.ticket.issue_type}
									{disabled}
								/>
							</div>
						{:else}
							<div class="grid gap-4 sm:grid-cols-2">
								<TextField
									name="table"
									class="font-mono"
									label={m.ih_table()}
									required
									hint={m.ih_table_hint()}
									placeholder="incident"
									bind:value={draft.ticket.table}
									{disabled}
								/>
								<TextField
									name="done_statuses"
									label={m.ih_done_states()}
									hint={m.ih_done_states_hint()}
									placeholder="Resolved, Closed, Canceled"
									bind:value={draft.ticket.done}
									{disabled}
								/>
							</div>
						{/if}
						<Checkbox
							name="activate_control"
							label={m.ih_activate_control()}
							hint={m.ih_activate_control_hint()}
							bind:checked={draft.ticket.activate_control}
						/>
						{#if fieldErrors.ticket_config}<p class="field-error">
								{fieldErrors.ticket_config.join(' ')}
							</p>{/if}
					</fieldset>
				{/if}
				{#if draft.method === 'POST' && !isTicket}
					<TextArea name="body" label={m.ih_body_label()} hint={m.ih_body_hint()} bind:value={draft.body} />
				{/if}

				<fieldset class="flex flex-col gap-4 rounded-md border border-border p-4">
					<legend class="px-1 text-sm font-semibold text-text">{m.ih_auth()}</legend>
					<Select
						name="auth_type"
						label={m.ih_auth_type()}
						bind:value={draft.auth_type}
						options={AUTH_TYPES.map((a) => ({ value: a, label: AUTH_LABEL[a]!() }))}
						errors={fieldErrors.auth_type}
					/>
					{#if draft.auth_type === 'api_key'}
						<TextField
							name="header_name"
							label={m.ih_key_header()}
							placeholder="X-API-Key"
							bind:value={draft.auth_config.header_name}
							{disabled}
						/>
					{:else if draft.auth_type === 'basic'}
						<TextField
							name="username"
							label={m.ih_username()}
							required
							bind:value={draft.auth_config.username}
							{disabled}
						/>
					{:else if draft.auth_type === 'oauth2'}
						<TextField
							name="token_url"
							type="url"
							label={m.ih_token_url()}
							required
							placeholder="https://auth.example.com/oauth2/token"
							bind:value={draft.auth_config.token_url}
							{disabled}
						/>
						<div class="grid gap-4 sm:grid-cols-2">
							<TextField
								name="client_id"
								label={m.ih_client_id()}
								required
								bind:value={draft.auth_config.client_id}
								{disabled}
							/>
							<TextField name="scope" label={m.ih_scope()} bind:value={draft.auth_config.scope} {disabled} />
						</div>
					{/if}
					{#if authSecret}
						{@render secretInput(authSecret, SECRET_LABEL[authSecret]?.() ?? authSecret)}
					{/if}
					{#if fieldErrors.auth_config}<p class="field-error">{fieldErrors.auth_config.join(' ')}</p>{/if}
				</fieldset>

				<fieldset class="flex flex-col gap-3 rounded-md border border-border p-4">
					<legend class="px-1 text-sm font-semibold text-text">{m.ih_headers()}</legend>
					{#each draft.headers as h, i (i)}
						<div class="flex flex-wrap items-end gap-2">
							<div class="min-w-40 flex-1">
								<label class="label" for="hdr-name-{i}">{m.ih_header_name()}</label>
								<input
									id="hdr-name-{i}"
									class="input font-mono"
									bind:value={h.name}
									placeholder="X-Tenant"
									{disabled}
								/>
							</div>
							<div class="min-w-40 flex-[2]">
								{#if h.secret}
									{@render secretInput(`header:${h.name}`, m.ih_header_value(), m.ih_header_secret_hint())}
								{:else}
									<label class="label" for="hdr-value-{i}">{m.ih_header_value()}</label>
									<input id="hdr-value-{i}" class="input font-mono" bind:value={h.value} {disabled} />
								{/if}
							</div>
							<label class="mb-2 inline-flex items-center gap-2 text-sm text-text">
								<input
									type="checkbox"
									class="size-4 accent-primary"
									bind:checked={h.secret}
									onchange={() => (h.value = '')}
									{disabled}
								/>
								{m.ih_secret()}
							</label>
							<button
								type="button"
								class="btn-ghost mb-0.5 h-9"
								aria-label={m.ih_remove_header({ name: h.name || String(i + 1) })}
								title={m.ih_remove_header({ name: h.name || String(i + 1) })}
								{disabled}
								onclick={() => removeHeader(i)}
							>
								<Trash aria-hidden="true" class="size-4" />
							</button>
						</div>
					{/each}
					{#if fieldErrors.headers}<p class="field-error">{fieldErrors.headers.join(' ')}</p>{/if}
					<div>
						<button type="button" class="btn-secondary" {disabled} onclick={addHeader}>
							<Plus aria-hidden="true" class="size-4" />
							{m.ih_add_header()}
						</button>
					</div>
				</fieldset>

				{#if !isTicket}<div class="grid gap-4 sm:grid-cols-2">
						<Select
							name="polling_minutes"
							label={m.ih_polling()}
							hint={m.ih_polling_hint()}
							bind:value={polling}
							options={POLLING.map((p) => ({ value: String(p), label: POLL_LABEL(p) }))}
							errors={fieldErrors.polling_minutes}
						/>
						<TextField
							name="records_path"
							class="font-mono"
							label={m.ih_records_path()}
							hint={m.ih_records_path_hint()}
							placeholder="data.items"
							bind:value={draft.records_path}
							errors={fieldErrors.records_path}
							{disabled}
						/>
					</div>{/if}
				<Checkbox
					name="verify_tls"
					label={m.ih_verify_tls()}
					hint={draft.verify_tls ? m.ih_verify_tls_hint() : m.ih_verify_tls_off()}
					bind:checked={draft.verify_tls}
				/>
			</div>
		</section>

		<section class="card xl:sticky xl:top-20" aria-labelledby="ih-ts-heading" data-tour="api-troubleshooter">
			<div class="flex items-center gap-3 border-b border-border px-4 py-3">
				<h2 id="ih-ts-heading" class="flex-1 text-base font-semibold text-text">
					{isTicket ? m.ih_check_title() : m.ih_troubleshooter()}
				</h2>
				<button type="button" class="btn-secondary" disabled={testing} onclick={runTest}>
					<Play aria-hidden="true" class="size-4" />
					{testing ? m.ih_testing() : isTicket ? m.ih_check() : m.ih_test()}
				</button>
			</div>
			<div class="p-4" aria-live="polite" aria-busy={testing}>
				{#if isTicket}
					{#if check}
						<p class="flex flex-wrap items-center gap-2 text-sm text-text" data-testid="ticket-check">
							<StatusBadge
								value={check.ok ? 'ok' : 'failing'}
								label={check.ok ? m.ih_status_ok() : m.ih_status_failing()}
							/>
							{check.message}
						</p>
					{:else}
						<p class="text-sm text-text-muted">{dirty ? m.ih_check_intro_unsaved() : m.ih_check_intro()}</p>
					{/if}
				{:else if report}
					<Troubleshooter {report} />
				{:else}
					<p class="text-sm text-text-muted">{dirty ? m.ih_ts_intro_unsaved() : m.ih_ts_intro()}</p>
				{/if}
			</div>
		</section>
	</div>

	{#if !isTicket}<section class="card" aria-labelledby="ih-map-heading">
			<h2 id="ih-map-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
				{m.ih_mapping()}
			</h2>
			<div class="p-4">
				{#if fieldErrors.mapping}<ErrorBanner messages={fieldErrors.mapping} />{/if}
				<FieldMapper
					bind:rules={draft.mapping}
					bind:matchOn={draft.match_on}
					fields={data.fields}
					{report}
					{disabled}
				/>
				{#if report?.preview.length}
					<details class="mt-4">
						<summary class="cursor-pointer text-sm font-medium text-text">
							{m.ih_preview({ count: report.preview.length })}
						</summary>
						<pre
							class="mt-2 max-h-72 overflow-auto rounded-md border border-border bg-page p-2 font-mono text-xs text-text">{JSON.stringify(
								report.preview,
								null,
								2
							)}</pre>
					</details>
				{/if}
			</div>
		</section>{/if}

	{#if data.canDelete}
		<section class="card flex flex-wrap items-center gap-4 p-4" aria-labelledby="ih-delete-heading">
			<div class="flex-1">
				<h2 id="ih-delete-heading" class="text-base font-semibold text-text">{m.ih_delete_title()}</h2>
				<p class="hint">{m.ih_delete_hint()}</p>
			</div>
			<form method="POST" action="?/delete" {@attach fromAction(enhance, () => onDelete)}>
				<button type="submit" class="btn-danger">
					<Trash aria-hidden="true" class="size-4" />
					{m.action_delete()}
				</button>
			</form>
		</section>
	{/if}

	{#if data.canChange}
		<form
			method="POST"
			action="?/save"
			class={[
				'sticky bottom-0 z-20 flex items-center justify-end gap-2 rounded-lg border border-border bg-surface/95 px-4 py-3 shadow-[0_-2px_8px_rgb(12_26_58/0.06)] backdrop-blur',
				!dirty && 'opacity-80'
			]}
			{@attach fromAction(enhance, () => submit)}
		>
			<input type="hidden" name="payload" value={payload} />
			<p class="mr-auto text-sm text-text-muted" role="status">{dirty ? m.fc_unsaved() : m.fc_all_saved()}</p>
			<button
				type="button"
				class="btn-secondary"
				disabled={!dirty || submitting}
				onclick={() => {
					draft = draftOf(conn);
					polling = String(conn.polling_minutes);
				}}
			>
				{m.fc_discard()}
			</button>
			<button type="submit" class="btn-primary" disabled={!dirty || submitting}>
				{submitting ? m.saving() : m.save()}
			</button>
		</form>
	{/if}
</div>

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
	import ModalFrame from '#lib/components/Modals/ModalFrame.svelte';
	import FileInput from '#lib/components/fields/FileInput.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import type { UpdatePlan } from './+page.server';

	/** Libraries (Spec §11.3.9): upload a file, load it into the catalog, unload it again. */
	let { data, form } = $props();
	let files = $state<FileList | null>(null);
	let uploading = $state(false);
	let loadingId = $state<string | null>(null);
	let target = $state<{ id: string; name: string; mode: 'unload' | 'delete' } | null>(null);
	let confirmOpen = $state(false);
	// R2-5: the update preview, then the update itself.
	let plan = $state<{ id: string; name: string; plan: UpdatePlan } | null>(null);
	let planOpen = $state(false);
	let updating = $state(false);
	let updateErrors = $state<string[] | null>(null);
	let starting = $state(false);
	const draftErrors = $derived(form && 'draftErrors' in form ? (form.draftErrors as string[]) : null);
	const p = $derived(plan?.plan);

	const uploadErrors = $derived(form && 'uploadErrors' in form ? (form.uploadErrors as string[]) : null);
	const fileErrors = $derived(form && 'fileErrors' in form ? (form.fileErrors as string[]) : null);
	const actionErrors = $derived(form && 'actionErrors' in form ? (form.actionErrors as string[]) : null);

	function objects(meta: Record<string, number>): string {
		return m.objects_summary({
			requirements: meta.requirements ?? 0,
			controls: meta.reference_controls ?? 0,
			threats: meta.threats ?? 0,
			matrices: meta.risk_matrices ?? 0
		});
	}

	/** A stored version newer than the loaded one is an update; an older one cannot be loaded. */
	function loadedVersion(urn: string): number | undefined {
		return (data.loadedVersions as Record<string, number>)[urn];
	}

	const CHANGE_KINDS = ['added', 'changed', 'removed'] as const;
	const KIND_LABEL = {
		added: () => m.lu_added(),
		changed: () => m.lu_changed(),
		removed: () => m.lu_removed()
	};

	function ask(id: string, name: string, mode: 'unload' | 'delete') {
		target = { id, name, mode };
		confirmOpen = true;
	}
</script>

<div class="flex max-w-6xl flex-col gap-6">
	{#if data.can.upload}
		<section aria-labelledby="library-upload" class="card p-6">
			<h2 id="library-upload" class="text-base font-semibold text-text">{m.library_upload()}</h2>
			<p class="mt-1 mb-4 text-sm text-text-muted">{m.library_upload_hint()}</p>
			<form
				method="POST"
				action="?/upload"
				enctype="multipart/form-data"
				class="flex flex-col gap-4"
				{@attach fromAction(enhance, () => () => {
					uploading = true;
					return async ({ result, update }) => {
						uploading = false;
						if (result.type === 'success') {
							toast.success(m.library_stored({ name: String(result.data?.stored ?? '') }));
							files = null;
						}
						await update();
					};
				})}
			>
				<ErrorBanner messages={uploadErrors} />
				<div class="grid grid-cols-1 items-start gap-4 sm:grid-cols-[1fr_auto]">
					<FileInput
						name="file"
						label={m.library_file()}
						accept=".yaml,.yml,.json,.xlsx,application/json,application/x-yaml,text/yaml,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
						required
						errors={fileErrors}
						bind:files
					/>
					<button type="submit" class="btn-primary sm:mt-6" disabled={uploading || !files?.length}>
						{uploading ? m.uploading() : m.library_upload()}
					</button>
				</div>
			</form>
		</section>
	{/if}

	{#if data.can.upload && data.templates.length}
		<section aria-labelledby="library-templates" class="card">
			<div class="border-b border-border px-4 py-3">
				<h2 id="library-templates" class="text-base font-semibold text-text">{m.library_templates()}</h2>
				<p class="mt-1 text-sm text-text-muted">{m.library_templates_hint()}</p>
			</div>
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.library_template_framework()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_provider()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.library_template_rows()}</th>
							<th scope="col" class="h-10 px-4 text-right font-medium">
								<span class="sr-only">{m.actions()}</span>
							</th>
						</tr>
					</thead>
					<tbody>
						{#each data.templates as template (template.key)}
							<tr class="border-b border-border last:border-0">
								<td class="h-11 px-4 py-2 text-text">
									<span class="font-medium">{template.title}</span>
									{#if template.edition}<span class="text-text-muted"> · {template.edition}</span>{/if}
									<span class="block text-text-muted">{template.note}</span>
								</td>
								<td class="h-11 px-4 text-text">{template.provider}</td>
								<td class="h-11 px-4 text-text">{template.requirements}</td>
								<td class="h-11 px-4 text-right whitespace-nowrap">
									<a
										class="btn-ghost h-8"
										href="/fe-api/stored-libraries/templates/{template.key}/"
										download="trioptix-template-{template.key}.xlsx"
										aria-label="{m.library_template_download()}: {template.title}"
									>
										{m.library_template_download()}
									</a>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</section>
	{/if}

	{#if data.can.build}
		<section aria-labelledby="library-builder" class="card">
			<div class="border-b border-border px-4 py-3">
				<h2 id="library-builder" class="text-base font-semibold text-text">{m.lb_title()}</h2>
				<p class="mt-1 text-sm text-text-muted">{m.lb_hint()}</p>
			</div>
			<form
				method="POST"
				action="?/newDraft"
				class="grid grid-cols-1 items-start gap-4 border-b border-border p-4 sm:grid-cols-[1fr_1fr_auto]"
				{@attach fromAction(enhance, () => () => {
					starting = true;
					return async ({ update }) => {
						starting = false;
						await update({ reset: false });
					};
				})}
			>
				{#if draftErrors}<div class="sm:col-span-3"><ErrorBanner messages={draftErrors} /></div>{/if}
				<TextField name="name" label={m.f_name()} required maxlength={255} />
				<TextField name="provider" label={m.f_provider()} maxlength={200} />
				<button type="submit" class="btn-primary sm:mt-6" disabled={starting}>
					{starting ? m.saving() : m.lb_new()}
				</button>
			</form>
			{#if data.drafts.length}
				<ul class="divide-y divide-border">
					{#each data.drafts as draft (draft.id)}
						<li class="flex flex-wrap items-center gap-3 px-4 py-3">
							<div class="min-w-48 flex-1">
								<a class="link font-medium" href="/libraries/drafts/{draft.id}">{draft.name}</a>
								<p class="text-xs text-text-muted">
									{draft.based_on ? m.lb_based_on({ name: draft.based_on.str }) : m.lb_from_scratch()}
									{#if draft.next_version}· {m.lb_next_version({ version: draft.next_version })}{/if}
								</p>
							</div>
							<StatusBadge
								value={draft.errors.length ? 'pending' : 'ok'}
								label={draft.errors.length ? m.lb_problems({ count: draft.errors.length }) : m.lb_ready()}
							/>
						</li>
					{/each}
				</ul>
			{:else}
				<p class="px-4 py-6 text-sm text-text-muted">{m.lb_none()}</p>
			{/if}
		</section>
	{/if}

	<section aria-labelledby="library-list" class="card">
		<h2 id="library-list" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.libraries_title()}
		</h2>
		{#if actionErrors}
			<div class="border-b border-border p-4"><ErrorBanner messages={actionErrors} /></div>
		{/if}
		{#if data.loadError}
			<div class="p-4">
				<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if data.libraries.length === 0}
			<EmptyState
				title={m.empty_title({ name: m.nav_libraries().toLowerCase() })}
				body={data.can.upload ? m.libraries_empty() : m.empty_cannot_add()}
			/>
		{:else}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_name()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_provider()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.library_version()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.library_objects()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.library_loaded_col()}</th>
							<th scope="col" class="h-10 px-4 text-right font-medium">
								<span class="sr-only">{m.actions()}</span>
							</th>
						</tr>
					</thead>
					<tbody>
						{#each data.libraries as library (library.id)}
							<tr class="border-b border-border last:border-0">
								<td class="h-11 px-4 py-2 text-text">
									<span class="font-medium">{library.name}</span>
									<span class="block text-text-muted">
										{library.ref_id}{#if library.builtin}
											· {m.f_builtin()}{/if}
									</span>
								</td>
								<td class="h-11 px-4 text-text">{library.provider}</td>
								<td class="h-11 px-4 text-text">{library.version}</td>
								<td class="h-11 px-4 text-text">{objects(library.objects_meta)}</td>
								<td class="h-11 px-4 text-text">{library.is_loaded ? m.yes() : m.no()}</td>
								<td class="h-11 px-4 text-right whitespace-nowrap">
									{#if data.can.build}
										<form method="POST" action="?/newDraft" class="inline">
											<input type="hidden" name="id" value={library.id} />
											<input type="hidden" name="name" value={library.name} />
											<button
												type="submit"
												class="btn-ghost h-8"
												aria-label="{m.lb_edit_copy()} {library.name}"
											>
												{m.lb_edit_copy()}
											</button>
										</form>
									{/if}
									{#if !library.is_loaded && data.can.update && (loadedVersion(library.urn) ?? Infinity) < library.version}
										<form
											method="POST"
											action="?/preview"
											class="inline"
											{@attach fromAction(enhance, () => () => {
												loadingId = library.id;
												return async ({ result, update }) => {
													loadingId = null;
													if (result.type === 'success' && result.data?.preview) {
														plan = {
															id: library.id,
															name: library.name,
															plan: result.data.preview as UpdatePlan
														};
														updateErrors = null;
														planOpen = true;
														return;
													}
													await update();
												};
											})}
										>
											<input type="hidden" name="id" value={library.id} />
											<button
												type="submit"
												class="btn-ghost h-8"
												disabled={loadingId !== null}
												aria-label="{m.lu_update()} {library.name}"
											>
												{loadingId === library.id ? m.loading() : m.lu_update()}
											</button>
										</form>
									{:else if !library.is_loaded && data.can.load && loadedVersion(library.urn) === undefined}
										<form
											method="POST"
											action="?/load"
											class="inline"
											{@attach fromAction(enhance, () => () => {
												loadingId = library.id;
												return async ({ result, update }) => {
													loadingId = null;
													if (result.type === 'success')
														toast.success(m.library_loaded({ name: library.name }));
													await update();
												};
											})}
										>
											<input type="hidden" name="id" value={library.id} />
											<input type="hidden" name="name" value={library.name} />
											<button
												type="submit"
												class="btn-ghost h-8"
												disabled={loadingId !== null}
												aria-label="{m.library_load()} {library.name}"
											>
												{loadingId === library.id ? m.loading() : m.library_load()}
											</button>
										</form>
									{/if}
									{#if library.is_loaded && data.can.unload && data.loadedIds[library.urn]}
										<button
											type="button"
											class="btn-ghost h-8 text-danger-text hover:text-danger-text"
											aria-label="{m.library_unload()} {library.name}"
											onclick={() => ask(data.loadedIds[library.urn] ?? '', library.name, 'unload')}
										>
											{m.library_unload()}
										</button>
									{/if}
									{#if !library.is_loaded && !library.builtin && data.can.remove}
										<button
											type="button"
											class="btn-ghost h-8 text-danger-text hover:text-danger-text"
											aria-label="{m.action_delete()} {library.name}"
											onclick={() => ask(library.id, library.name, 'delete')}
										>
											{m.action_delete()}
										</button>
									{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
	</section>
</div>

{#if plan && p}
	<ModalFrame
		bind:open={planOpen}
		title={m.lu_title({ name: plan.name, from: p.from_version, to: p.to_version })}
		description={m.lu_body()}
	>
		<form
			method="POST"
			action="?/update"
			class="flex flex-col gap-4"
			{@attach fromAction(enhance, () => () => {
				updating = true;
				updateErrors = null;
				return async ({ result, update }) => {
					updating = false;
					if (result.type === 'success') {
						planOpen = false;
						toast.success(m.lu_done({ name: plan?.name ?? '' }));
					} else if (result.type === 'failure') {
						const d = result.data as Record<string, unknown> | undefined;
						updateErrors = (d?.updateErrors as string[] | undefined) ?? [m.non_field_error()];
						return;
					}
					await update();
				};
			})}
		>
			{#if p.blockers.length}<ErrorBanner messages={p.blockers} />{/if}
			{#if updateErrors}<ErrorBanner messages={updateErrors} />{/if}
			<input type="hidden" name="id" value={plan.id} />
			<input type="hidden" name="name" value={plan.name} />

			<section aria-labelledby="lu-requirements" class="flex flex-col gap-2">
				<h3 id="lu-requirements" class="text-sm font-semibold text-text">{m.lu_requirements()}</h3>
				{#each CHANGE_KINDS as kind (kind)}
					<details
						class="text-sm"
						open={kind !== 'changed' && p.requirements[kind].length > 0 && p.requirements[kind].length <= 10}
					>
						<summary class="cursor-pointer text-text">
							{KIND_LABEL[kind]()} <span class="text-text-muted">({p.requirements[kind].length})</span>
						</summary>
						{#if p.requirements[kind].length}
							<ul class="mt-1 max-h-40 overflow-y-auto pl-4 text-text-muted">
								{#each p.requirements[kind] as row (row.urn)}
									<li>{[row.ref_id, row.name].filter(Boolean).join(' ')}</li>
								{/each}
							</ul>
						{/if}
					</details>
				{/each}
				<p class="text-sm text-text-muted">
					{m.lu_objects({
						controls:
							p.reference_controls.added + p.reference_controls.changed + p.reference_controls.removed,
						threats: p.threats.added + p.threats.changed + p.threats.removed,
						matrices: p.risk_matrices.added + p.risk_matrices.changed + p.risk_matrices.removed
					})}
				</p>
			</section>

			<section aria-labelledby="lu-audits" class="flex flex-col gap-2">
				<h3 id="lu-audits" class="text-sm font-semibold text-text">{m.lu_audits()}</h3>
				{#if p.audits.length}
					<table class="w-full text-left text-sm">
						<thead class="border-b border-border text-text-muted">
							<tr>
								<th scope="col" class="h-8 pr-2 font-medium">{m.lu_audit()}</th>
								<th scope="col" class="h-8 px-2 text-right font-medium">{m.lu_audit_added()}</th>
								<th scope="col" class="h-8 px-2 text-right font-medium">{m.lu_audit_archived()}</th>
								<th scope="col" class="h-8 pl-2 text-right font-medium">{m.lu_audit_kept()}</th>
							</tr>
						</thead>
						<tbody>
							{#each p.audits as row (row.id)}
								<tr class="border-b border-border last:border-0">
									<td class="h-9 pr-2 text-text">{row.name}</td>
									<td class="h-9 px-2 text-right text-text">{row.added}</td>
									<td class="h-9 px-2 text-right text-text">{row.archived}</td>
									<td class="h-9 pl-2 text-right text-text">{row.kept}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				{:else}
					<p class="text-sm text-text-muted">{m.lu_no_audits()}</p>
				{/if}
			</section>

			<div class="flex justify-end gap-2">
				<button type="button" class="btn-secondary" onclick={() => (planOpen = false)}>
					{m.cancel()}
				</button>
				<button type="submit" class="btn-primary" disabled={updating || p.blockers.length > 0}>
					{updating ? m.saving() : m.lu_update()}
				</button>
			</div>
		</form>
	</ModalFrame>
{/if}

{#if target?.mode === 'unload'}
	<DeleteConfirmModal
		bind:open={confirmOpen}
		endpoint="loaded-libraries"
		id={target.id}
		name={target.name}
		action="?/unload"
		title={m.library_unload_title({ name: target.name })}
		body={m.library_unload_body()}
		confirmLabel={m.library_unload()}
		doneText={m.library_unloaded({ name: target.name })}
	/>
{:else if target?.mode === 'delete'}
	<DeleteConfirmModal
		bind:open={confirmOpen}
		endpoint="stored-libraries"
		id={target.id}
		name={target.name}
		withCascade={false}
	/>
{/if}

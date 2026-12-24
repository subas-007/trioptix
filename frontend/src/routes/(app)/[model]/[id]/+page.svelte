<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import DetailView from '#lib/components/DetailView.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import AutocompleteSelect from '#lib/components/fields/AutocompleteSelect.svelte';
	import RequirementTree, { type TreeNode } from '#lib/components/RequirementTree.svelte';
	import RiskMatrixGrid, { isDrawable, type MatrixDefinition } from '#lib/components/RiskMatrixGrid.svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { getModel, labelOf, type RelatedDef } from '#lib/utils/crud.ts';
	import { formatBytes, formatDate, formatValue } from '#lib/utils/format.ts';
	import EvidenceUploadForm from '#lib/components/EvidenceUploadForm.svelte';
	import type { ApiObject, Ref } from '#lib/types.ts';

	let { data, form } = $props();
	const def = $derived(getModel(data.urlModel)!);
	const members = $derived((data.obj.users as Ref[] | undefined) ?? []);
	const isSelf = $derived(data.urlModel === 'users' && data.obj.id === data.user.id);
	let toAdd = $state<string[]>([]);
	const usersDef = getModel('users')!;
	const treeNodes = $derived((data.tree?.children ?? []) as TreeNode[]);
	const groupNames = $derived(
		Object.fromEntries(
			((data.obj.implementation_groups_definition as { ref_id: string; name: string }[] | null) ?? []).map(
				(g) => [g.ref_id, g.name]
			)
		)
	);
	const matrix = $derived(data.obj.json_definition as MatrixDefinition | undefined);

	const done = (text: string) => () => {
		return async ({ result, update }: { result: { type: string }; update: () => Promise<void> }) => {
			// A duplicate answers with a redirect to the copy; the toast follows the server's answer.
			if (result.type === 'success' || result.type === 'redirect') toast.success(text);
			await update();
		};
	};
	const relatedRows = (id: string) => data.related.find((r) => r.id === id);
	const objRights = $derived((data.obj.permissions ?? {}) as Record<string, boolean>);
</script>

{#key data.obj.id}
	<DetailView urlModel={data.urlModel} obj={data.obj} choices={data.choices} schema={data.schema}>
		{#snippet actions()}
			{#if def.duplicate && objRights.duplicate}
				<form method="POST" action="?/duplicate" {@attach fromAction(enhance, () => done(m.duplicated()))}>
					<button type="submit" class="btn-secondary">{m.duplicate()}</button>
				</form>
			{/if}
			{#if def.activation && data.obj.permissions?.change && !isSelf}
				<form
					method="POST"
					action={data.obj.is_active ? '?/deactivate' : '?/activate'}
					{@attach fromAction(enhance, () => done(m.updated()))}
				>
					<button type="submit" class="btn-secondary">
						{data.obj.is_active ? m.deactivate() : m.activate()}
					</button>
				</form>
			{/if}
		{/snippet}

		{#if form?.actionError}
			<ErrorBanner messages={form.actionError} />
		{/if}

		{#if def.tree}
			<section aria-labelledby="tree-heading" class="card">
				<h2 id="tree-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.tree_title()}
				</h2>
				{#if data.treeError}
					<div class="p-4">
						<ErrorBanner
							messages={data.treeError}
							onretry={() => goto(page.url.href, { refreshAll: true })}
						/>
					</div>
				{:else if treeNodes.length}
					<RequirementTree nodes={treeNodes} groups={groupNames} />
				{:else}
					<EmptyState title={m.empty_title({ name: m.tree_title().toLowerCase() })} body={m.tree_empty()} />
				{/if}
			</section>
		{/if}

		{#if def.matrix}
			<section aria-labelledby="matrix-heading" class="card">
				<h2 id="matrix-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.matrix_title()}
				</h2>
				{#if isDrawable(matrix)}
					<div class="pt-3"><RiskMatrixGrid definition={matrix} /></div>
				{:else}
					<p class="p-4 text-sm text-text-muted">{m.matrix_invalid()}</p>
				{/if}
			</section>
		{/if}

		{#if def.revisions}
			{@render revisionTable()}
		{/if}

		{#each (def.related ?? []).filter((rel) => relatedRows(rel.id)) as rel (rel.id)}
			{@render relatedTable(rel, relatedRows(rel.id))}
		{/each}

		{#if def.members}
			<section aria-labelledby="members-heading" class="card">
				<h2 id="members-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.members()}
				</h2>
				{#if members.length}
					<div class="relative overflow-x-auto">
						<table class="w-full text-left text-sm">
							<thead class="border-b border-border bg-page text-text-muted">
								<tr>
									<th scope="col" class="h-10 px-4 font-medium">{m.f_user()}</th>
									<th scope="col" class="h-10 px-4 text-right font-medium">
										<span class="sr-only">{m.actions()}</span>
									</th>
								</tr>
							</thead>
							<tbody>
								{#each members as member (member.id)}
									<tr class="border-b border-border last:border-0">
										<td class="h-11 px-4 text-text">
											<a class="link" href="/users/{member.id}">{member.str}</a>
										</td>
										<td class="h-11 px-4 text-right">
											{#if data.obj.permissions?.change}
												<form
													method="POST"
													action="?/members"
													{@attach fromAction(enhance, () => done(m.updated()))}
												>
													<input type="hidden" name="remove" value={member.id} />
													<button
														type="submit"
														class="btn-ghost h-8 text-danger-text hover:text-danger-text"
														aria-label="{m.remove()} {member.str}"
													>
														{m.remove()}
													</button>
												</form>
											{/if}
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				{:else}
					<EmptyState
						title={m.empty_title({ name: m.members().toLowerCase() })}
						body={data.obj.permissions?.change ? m.members_empty_can_add() : m.empty_cannot_add()}
					/>
				{/if}
				{#if data.obj.permissions?.change}
					<form
						method="POST"
						action="?/members"
						class="flex flex-wrap items-end gap-3 border-t border-border p-4"
						{@attach fromAction(enhance, () => () => async ({ result, update }) => {
							if (result.type === 'success') {
								toast.success(m.updated());
								toAdd = [];
							}
							await update();
						})}
					>
						<div class="min-w-64 flex-1">
							<AutocompleteSelect
								name="add"
								label={m.add_member()}
								multiple
								bind:value={toAdd}
								endpoint="/fe-api/users/"
								toOption={(o) => ({ value: String(o.id), label: labelOf(usersDef, o) })}
							/>
						</div>
						<button type="submit" class="btn-primary" disabled={toAdd.length === 0}>{m.add_member()}</button>
					</form>
				{/if}
			</section>
		{/if}
	</DetailView>
{/key}

{#snippet revisionTable()}
	<section aria-labelledby="revisions-heading" class="card">
		<h2 id="revisions-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.evidence_revisions()}
		</h2>
		{#if data.revisionsFailed}
			<div class="p-4">
				<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if data.revisions.length}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.evidence_version()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.evidence_content()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.evidence_size()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_observation()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_created_at()}</th>
						</tr>
					</thead>
					<tbody>
						{#each data.revisions as rev (rev.id)}
							<tr class="border-b border-border align-top last:border-0">
								<td class="px-4 py-3 text-text">v{rev.version}</td>
								<td class="px-4 py-3 text-text">
									<div class="flex flex-col gap-1">
										{#if rev.has_attachment}
											<a
												class="link"
												href="/fe-api/evidence-revisions/{rev.id}/attachment/"
												download
												aria-label="{m.evidence_download()} {rev.filename} (v{rev.version})"
											>
												{rev.filename}
											</a>
										{/if}
										{#if rev.link}
											<a class="link" href={String(rev.link)} target="_blank" rel="noopener noreferrer">
												{m.evidence_open_link()}
											</a>
										{/if}
									</div>
								</td>
								<td class="px-4 py-3 text-text">{rev.has_attachment ? formatBytes(rev.size) : m.none()}</td>
								<td class="px-4 py-3 break-words whitespace-pre-line text-text">
									{rev.observation || m.none()}
								</td>
								<td class="px-4 py-3 text-text">{formatDate(rev.created_at)}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{:else}
			<EmptyState
				title={m.empty_title({ name: m.evidence_revisions().toLowerCase() })}
				body={objRights.add_revision ? m.evidence_revisions_empty() : m.empty_cannot_add()}
			/>
		{/if}
		{#if objRights.add_revision}
			<div class="border-t border-border p-4">
				<h3 class="text-sm font-semibold text-text">{m.evidence_add_revision()}</h3>
				<p class="mt-1 mb-4 text-sm text-text-muted">{m.evidence_add_revision_hint()}</p>
				<EvidenceUploadForm
					action="?/revision"
					errors={form && 'uploadErrors' in form ? form.uploadErrors : null}
					submitLabel={m.evidence_upload_submit()}
				/>
			</div>
		{/if}
	</section>
{/snippet}

{#snippet relatedTable(rel: RelatedDef, loaded: { rows: ApiObject[]; failed: boolean } | undefined)}
	<section aria-labelledby="related-{rel.id}-heading" class="card">
		<h2
			id="related-{rel.id}-heading"
			class="border-b border-border px-4 py-3 text-base font-semibold text-text"
		>
			{rel.title()}
		</h2>
		{#if loaded?.failed}
			<div class="p-4">
				<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if loaded?.rows.length}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							{#each rel.columns as col (col.field)}
								<th scope="col" class="h-10 px-4 font-medium">{col.label()}</th>
							{/each}
						</tr>
					</thead>
					<tbody>
						{#each loaded.rows as row (row.id)}
							<tr class="border-b border-border last:border-0 hover:bg-page">
								{#each rel.columns as col, i (col.field)}
									<td class="h-11 px-4 text-text">
										{#if i === 0}
											<a class="link font-medium" href="{rel.href}/{row.id}">
												{formatValue(col, row[col.field], data.choices)}
											</a>
										{:else}
											{formatValue(col, row[col.field], data.choices)}
										{/if}
									</td>
								{/each}
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{:else}
			<EmptyState title={m.empty_title({ name: rel.title().toLowerCase() })} body={rel.empty()} />
		{/if}
	</section>
{/snippet}

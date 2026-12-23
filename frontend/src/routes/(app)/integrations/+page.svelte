<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import Cable from '@lucide/svelte/icons/cable';
	import Plus from '@lucide/svelte/icons/plus';
	import { enhance } from '$app/forms';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import { NAV_ICONS } from '#lib/components/SideBar/icons.ts';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import FieldShell from '#lib/components/fields/FieldShell.svelte';
	import { getModel } from '#lib/utils/crud.ts';
	import { toggleDrawer, drawers } from '#lib/utils/drawers.svelte.ts';
	import { formatDate } from '#lib/utils/format.ts';
	import { connectionStatus, type Connection } from '#lib/utils/integrations.ts';

	/**
	 * API integration hub (release 2, request 4). One card per kind of source — patch, vulnerability,
	 * asset, risk and threat-intelligence tools — and one for any other source, each listing its
	 * connections with their last dry run. A new connection starts here and is set up on its page.
	 */
	let { data, form } = $props();

	const CATEGORY_TEXT: Record<string, { title: () => string; body: () => string }> = {
		patch_management: { title: () => m.ih_cat_patch(), body: () => m.ih_cat_patch_body() },
		vulnerability_management: { title: () => m.ih_cat_vuln(), body: () => m.ih_cat_vuln_body() },
		asset_management: { title: () => m.ih_cat_asset(), body: () => m.ih_cat_asset_body() },
		risk_management: { title: () => m.ih_cat_risk(), body: () => m.ih_cat_risk_body() },
		threat_intelligence: { title: () => m.ih_cat_threat(), body: () => m.ih_cat_threat_body() }
	};
	const categorized = $derived(new Set(data.targets.categories.map((c) => c.module)));
	const others = $derived(data.targets.modules.map((t) => t.module).filter((mod) => !categorized.has(mod)));
	const cards = $derived([
		...data.targets.categories.map((c) => ({
			key: c.key,
			modules: [c.module],
			title: CATEGORY_TEXT[c.key]?.title() ?? c.key,
			body: CATEGORY_TEXT[c.key]?.body() ?? '',
			icon: NAV_ICONS[`/${c.module}`] ?? Cable
		})),
		{ key: 'other', modules: others, title: m.ih_cat_other(), body: m.ih_cat_other_body(), icon: Cable }
	]);
	const byModule = (modules: string[]) =>
		data.connections.filter((c: Connection) => modules.includes(c.module));
	const moduleLabel = (mod: string) => getModel(mod)?.plural() ?? mod;
	const STATUS_LABEL = {
		ok: () => m.ih_status_ok(),
		failing: () => m.ih_status_failing(),
		untested: () => m.ih_status_untested(),
		disabled: () => m.ih_status_disabled()
	};
	const domains = $derived(page.data.domains as { id: string; str: string }[]);
	const values = $derived((form?.values ?? {}) as Record<string, string>);
	const fieldErrors = $derived((form?.fieldErrors ?? {}) as Record<string, string[]>);
	let submitting = $state(false);
	const onCreate: NonNullable<Parameters<typeof enhance>[1]> = () => {
		submitting = true;
		return async ({ update }) => {
			await update({ reset: false });
			submitting = false;
		};
	};
</script>

<div class="flex max-w-6xl flex-col gap-4">
	<p class="hint max-w-3xl">{m.ih_intro()}</p>

	<div class="grid gap-4 lg:grid-cols-2" data-tour="api-hub">
		{#each cards as card (card.key)}
			{const list = $derived(byModule(card.modules))}
			{const drawerId = $derived(`ih-new-${card.key}`)}
			<section class="card flex flex-col" aria-labelledby="{drawerId}-heading">
				<div class="flex items-start gap-3 border-b border-border px-4 py-3">
					<span class="mt-0.5 rounded-md bg-primary-subtle p-2 text-primary" aria-hidden="true">
						<card.icon class="size-4" />
					</span>
					<div class="flex-1">
						<h2 id="{drawerId}-heading" class="text-base font-semibold text-text">{card.title}</h2>
						<p class="text-sm text-text-muted">{card.body}</p>
					</div>
					{#if data.canAdd}
						<button
							type="button"
							class="btn-secondary"
							aria-expanded={drawers.active === drawerId}
							aria-controls={drawerId}
							aria-label="{m.ih_add()}: {card.title}"
							onclick={() => toggleDrawer(drawerId)}
						>
							<Plus aria-hidden="true" class="size-4" />
							{m.ih_add()}
						</button>
					{/if}
				</div>
				{#if data.canAdd}
					<InlineDrawer
						id={drawerId}
						title={m.ih_new_title({ category: card.title })}
						description={m.ih_new_hint()}
					>
						{#snippet children({ close })}
							<form
								method="POST"
								action="?/create"
								class="flex flex-col gap-4"
								{@attach fromAction(enhance, () => onCreate)}
							>
								{#if form?.formErrors?.length && drawers.active === drawerId}
									<ErrorBanner messages={form.formErrors} />
								{/if}
								<div class="grid gap-4 sm:grid-cols-2">
									<FieldShell id="{drawerId}-name" label={m.f_name()} required errors={fieldErrors.name}>
										{#snippet children({ describedBy })}
											<input
												id="{drawerId}-name"
												name="name"
												class="input"
												required
												maxlength="200"
												value={values.name ?? ''}
												placeholder={m.ih_name_placeholder()}
												aria-describedby={describedBy}
											/>
										{/snippet}
									</FieldShell>
									{#if card.modules.length > 1}
										<FieldShell
											id="{drawerId}-module"
											label={m.ih_module()}
											required
											errors={fieldErrors.module}
										>
											{#snippet children({ describedBy })}
												<select
													id="{drawerId}-module"
													name="module"
													class="input"
													aria-describedby={describedBy}
												>
													{#each card.modules as mod (mod)}
														<option value={mod} selected={values.module === mod}>{moduleLabel(mod)}</option>
													{/each}
												</select>
											{/snippet}
										</FieldShell>
									{:else}
										<input type="hidden" name="module" value={card.modules[0]} />
									{/if}
									<FieldShell
										id="{drawerId}-folder"
										label={m.ih_target_domain()}
										required
										hint={m.ih_target_domain_hint()}
										errors={fieldErrors.target_folder}
									>
										{#snippet children({ describedBy })}
											<select
												id="{drawerId}-folder"
												name="target_folder"
												class="input"
												required
												aria-describedby={describedBy}
											>
												<option value="">{m.ih_choose_domain()}</option>
												{#each domains as d (d.id)}
													<option value={d.id} selected={values.target_folder === d.id}>{d.str}</option>
												{/each}
											</select>
										{/snippet}
									</FieldShell>
									<FieldShell
										id="{drawerId}-url"
										label={m.ih_base_url()}
										required
										hint={m.ih_base_url_hint()}
										errors={fieldErrors.base_url}
									>
										{#snippet children({ describedBy })}
											<input
												id="{drawerId}-url"
												name="base_url"
												type="url"
												class="input font-mono"
												required
												value={values.base_url ?? ''}
												placeholder="https://api.example.com/v1/findings"
												aria-describedby={describedBy}
											/>
										{/snippet}
									</FieldShell>
								</div>
								<div
									class="sticky bottom-0 -mx-4 flex justify-end gap-2 border-t border-border bg-surface/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6"
								>
									<button type="button" class="btn-secondary" onclick={close}>{m.cancel()}</button>
									<button type="submit" class="btn-primary" disabled={submitting}>
										{submitting ? m.saving() : m.ih_create()}
									</button>
								</div>
							</form>
						{/snippet}
					</InlineDrawer>
				{/if}
				{#if list.length}
					<ul class="divide-y divide-border">
						{#each list as c (c.id)}
							{const status = $derived(connectionStatus(c))}
							<li class="flex flex-wrap items-center gap-3 px-4 py-3">
								<div class="min-w-48 flex-1">
									<a class="link font-medium" href="/integrations/{c.id}">{c.name}</a>
									<p class="truncate font-mono text-xs text-text-muted" title={c.base_url}>{c.base_url}</p>
									<p class="text-xs text-text-muted">
										{moduleLabel(c.module)} → {c.target_folder.str}
										{#if c.last_import}
											· {m.ih_last_import_short({
												when: formatDate(c.last_import.at),
												created: c.last_import.created,
												updated: c.last_import.updated
											})}
										{/if}
									</p>
								</div>
								<StatusBadge value={status} label={STATUS_LABEL[status]()} />
							</li>
						{/each}
					</ul>
				{:else}
					<p class="px-4 py-6 text-sm text-text-muted">{m.ih_none_yet()}</p>
				{/if}
			</section>
		{/each}
	</div>
</div>

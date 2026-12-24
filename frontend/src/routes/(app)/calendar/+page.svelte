<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import type { CalendarEvent } from './+page.server';

	/** R2-6: a month of dates. Each entry links to its object; overdue ones say so in words. */
	let { data } = $props();
	const FIELD: Record<CalendarEvent['field'], () => string> = {
		eta: () => m.cal_eta(),
		due_date: () => m.cal_due(),
		expiry_date: () => m.cal_expires()
	};
	const byDay = $derived(
		data.events.reduce<Record<string, CalendarEvent[]>>((acc, e) => {
			(acc[e.date] ??= []).push(e);
			return acc;
		}, {})
	);
	const weeks = $derived(
		Array.from({ length: data.days.length / 7 }, (_, i) => data.days.slice(i * 7, i * 7 + 7))
	);
	const monthKey = $derived(`${data.year}-${String(data.month).padStart(2, '0')}`);
	const fmt = (opts: Intl.DateTimeFormatOptions) =>
		new Intl.DateTimeFormat(getLocale(), { timeZone: 'UTC', ...opts });
	const heading = $derived(
		fmt({ month: 'long', year: 'numeric' }).format(new Date(Date.UTC(data.year, data.month - 1, 1)))
	);
	const weekdays = $derived(
		data.days.slice(0, 7).map((d) => ({
			short: fmt({ weekday: 'short' }).format(new Date(`${d}T00:00:00Z`)),
			long: fmt({ weekday: 'long' }).format(new Date(`${d}T00:00:00Z`))
		}))
	);
	const dayLabel = (d: string) => fmt({ dateStyle: 'full' }).format(new Date(`${d}T00:00:00Z`));
	const inMonth = (d: string) => d.startsWith(monthKey);
	const listDays = $derived(Object.keys(byDay).filter(inMonth).sort());
</script>

{#snippet entry(e: CalendarEvent)}
	<a
		class="link block truncate text-xs {e.overdue ? 'font-medium text-danger-text' : ''}"
		href="/{e.model}/{e.id}"
		title={e.name}
	>
		<span class="text-text-muted">{FIELD[e.field]()}</span>
		{e.name}{#if e.overdue}<span> · {m.overdue_marker()}</span>{/if}
	</a>
{/snippet}

<div class="flex flex-col gap-4">
	<div class="flex flex-wrap items-center gap-2">
		<h2 class="flex-1 font-heading text-lg font-semibold text-text">{heading}</h2>
		<a class="btn-secondary" href="?month={data.prev}" aria-label={m.cal_previous()}>‹</a>
		<a class="btn-secondary" href="/calendar">{m.cal_today()}</a>
		<a class="btn-secondary" href="?month={data.next}" aria-label={m.cal_next()}>›</a>
	</div>
	<p class="text-sm text-text-muted">{m.cal_hint()}</p>

	{#if data.loadError}
		<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
	{:else}
		<div class="card hidden overflow-x-auto md:block">
			<table class="w-full table-fixed text-left text-sm">
				<caption class="sr-only">{heading}</caption>
				<thead class="border-b border-border bg-page text-text-muted">
					<tr>
						{#each weekdays as w (w.long)}
							<th scope="col" class="h-10 px-2 font-medium">
								<abbr title={w.long} class="no-underline">{w.short}</abbr>
							</th>
						{/each}
					</tr>
				</thead>
				<tbody>
					{#each weeks as week (week[0])}
						<tr class="border-b border-border last:border-0">
							{#each week as day (day)}
								<td
									class="h-28 border-r border-border p-1.5 align-top last:border-r-0 {inMonth(day)
										? ''
										: 'bg-page'}"
								>
									<span
										class="mb-1 inline-flex size-6 items-center justify-center rounded-full text-xs {day ===
										data.today
											? 'bg-primary font-semibold text-on-primary'
											: inMonth(day)
												? 'text-text'
												: 'text-text-muted'}"
									>
										<span aria-hidden="true">{Number(day.slice(8))}</span>
										<span class="sr-only">{dayLabel(day)}</span>
									</span>
									<ul class="flex flex-col gap-0.5">
										{#each byDay[day] ?? [] as e (e.model + e.id + e.field)}
											<li>{@render entry(e)}</li>
										{/each}
									</ul>
								</td>
							{/each}
						</tr>
					{/each}
				</tbody>
			</table>
		</div>

		<div class="card md:hidden">
			{#if listDays.length}
				<ul>
					{#each listDays as day (day)}
						<li class="border-b border-border p-4 last:border-0">
							<h3 class="text-sm font-semibold text-text">{dayLabel(day)}</h3>
							<ul class="mt-1 flex flex-col gap-1">
								{#each byDay[day] as e (e.model + e.id + e.field)}
									<li>{@render entry(e)}</li>
								{/each}
							</ul>
						</li>
					{/each}
				</ul>
			{:else}
				<EmptyState title={m.cal_empty_title()} body={m.cal_empty()} />
			{/if}
		</div>
	{/if}
</div>

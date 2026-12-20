import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import {
  CALENDAR_DAY_GROUP_THRESHOLD,
  buildCalendarDaySeriesGroups,
  shouldGroupCalendarDayItems,
  toggleExpandedGroupKey,
} from './calendarDayGrouping';
import {
  CalendarDayDetailModal,
  type CalendarDayWatchItem,
} from './CalendarDayDetailModal';
import { CalendarDayWatchList } from './CalendarDayWatchList';

function buildSampleEpisodes(count: number): CalendarDayWatchItem[] {
  const out: CalendarDayWatchItem[] = [];
  for (let i = 0; i < count; i += 1) {
    const isBreakingBad = i < 15;
    const seriesId = isBreakingBad ? 1396 : 95396;
    const title = isBreakingBad ? 'Breaking Bad' : 'Severance';
    const posterPath = isBreakingBad ? '/bb.jpg' : '/sev.jpg';
    const seasonNumber = isBreakingBad ? (i < 10 ? 1 : 2) : 1;
    const episodeNumber = isBreakingBad ? (i < 10 ? i + 1 : i - 9) : i - 14;
    const subtitle = `S${String(seasonNumber).padStart(2, '0')}E${String(
      episodeNumber
    ).padStart(2, '0')} - Episodio ${i + 1}`;
    out.push({
      id: `ep-${i + 1}`,
      title,
      subtitle,
      posterPath,
      seriesId,
      seasonNumber,
      rating: i === 0 ? 9.5 : null,
    });
  }
  return out;
}

describe('CalendarDayDetailModal & Mobile Calendar Day Grouping (> 25 threshold)', () => {
  it('uses threshold 25 and renders normal flat episode list when day has 25 items', () => {
    expect(CALENDAR_DAY_GROUP_THRESHOLD).toBe(25);

    const items25 = buildSampleEpisodes(25);
    expect(shouldGroupCalendarDayItems(items25)).toBe(false);

    const desktopHtml = renderToStaticMarkup(
      <CalendarDayDetailModal
        isOpen={true}
        onClose={() => {}}
        dayNumber={7}
        monthName="Agosto"
        year={2026}
        itemTypeLabelSingular="episodio registrato"
        itemTypeLabelPlural="episodi registrati"
        items={items25}
      />
    );

    const flatRowsCount = (desktopHtml.match(/data-testid="calendar-day-flat-row"/g) || []).length;
    const groupRowsCount = (desktopHtml.match(/data-testid="calendar-day-series-group"/g) || [])
      .length;

    expect(flatRowsCount).toBe(25);
    expect(groupRowsCount).toBe(0);
    expect(desktopHtml).toContain('25 episodi registrati');
    expect(desktopHtml).toContain('S01E01 - Episodio 1');
    expect(desktopHtml).toContain('S01E10 - Episodio 25');

    const mobileHtml = renderToStaticMarkup(
      <CalendarDayWatchList items={items25} variant="mobile" />
    );
    expect((mobileHtml.match(/data-testid="calendar-day-flat-row"/g) || []).length).toBe(25);
  });

  it('groups by series with poster, title, episode count and season range when day has 26 items, and expands on toggle', () => {
    const items26 = buildSampleEpisodes(26);
    expect(shouldGroupCalendarDayItems(items26)).toBe(true);

    const groups = buildCalendarDaySeriesGroups(items26);
    expect(groups).toHaveLength(2);
    expect(groups[0].seriesTitle).toBe('Breaking Bad');
    expect(groups[0].episodeCount).toBe(15);
    expect(groups[0].episodeCountLabel).toBe('15 episodi');
    expect(groups[0].seasonRangeLabel).toBe('S01–S02');
    expect(groups[0].posterPath).toBe('/bb.jpg');

    expect(groups[1].seriesTitle).toBe('Severance');
    expect(groups[1].episodeCount).toBe(11);
    expect(groups[1].episodeCountLabel).toBe('11 episodi');
    expect(groups[1].seasonRangeLabel).toBe('S01');
    expect(groups[1].posterPath).toBe('/sev.jpg');

    const collapsedHtml = renderToStaticMarkup(
      <CalendarDayDetailModal
        isOpen={true}
        onClose={() => {}}
        dayNumber={7}
        monthName="Agosto"
        year={2026}
        itemTypeLabelSingular="episodio registrato"
        itemTypeLabelPlural="episodi registrati"
        items={items26}
      />
    );

    expect((collapsedHtml.match(/data-testid="calendar-day-flat-row"/g) || []).length).toBe(0);
    expect((collapsedHtml.match(/data-testid="calendar-day-series-group"/g) || []).length).toBe(2);
    expect((collapsedHtml.match(/data-testid="calendar-day-group-episodes"/g) || []).length).toBe(
      0
    );
    expect(collapsedHtml).toContain('Breaking Bad');
    expect(collapsedHtml).toContain('15 episodi');
    expect(collapsedHtml).toContain('S01–S02');
    expect(collapsedHtml).toContain('Severance');
    expect(collapsedHtml).toContain('11 episodi');
    expect(collapsedHtml).toContain('S01');
    expect(collapsedHtml).not.toContain('S01E01 - Episodio 1');

    // Simulate tapping Breaking Bad row -> expands its 15 episodes, Severance stays collapsed
    const expandedSet = toggleExpandedGroupKey(new Set<string>(), 'series-1396');
    expect(expandedSet.has('series-1396')).toBe(true);

    const expandedHtml = renderToStaticMarkup(
      <CalendarDayDetailModal
        isOpen={true}
        onClose={() => {}}
        dayNumber={7}
        monthName="Agosto"
        year={2026}
        itemTypeLabelSingular="episodio registrato"
        itemTypeLabelPlural="episodi registrati"
        items={items26}
        initialExpandedGroupKeys={expandedSet}
      />
    );
    expect((expandedHtml.match(/data-testid="calendar-day-group-episodes"/g) || []).length).toBe(1);
    expect(expandedHtml).toContain('S01E01 - Episodio 1');
    expect(expandedHtml).toContain('S02E05 - Episodio 15');
    expect(expandedHtml).not.toContain('S01E11 - Episodio 26');

    // Tapping again collapses it
    const collapsedAgain = toggleExpandedGroupKey(expandedSet, 'series-1396');
    expect(collapsedAgain.has('series-1396')).toBe(false);

    // Mobile list uses exact same threshold and grouping
    const mobileGroupedHtml = renderToStaticMarkup(
      <CalendarDayWatchList items={items26} variant="mobile" />
    );
    expect((mobileGroupedHtml.match(/data-testid="calendar-day-series-group"/g) || []).length).toBe(
      2
    );
    expect(mobileGroupedHtml).toContain('15 episodi');
    expect(mobileGroupedHtml).toContain('S01–S02');
  });

  it('keeps day cell badge count and month total episode count strictly invariant', () => {
    const day7Items = buildSampleEpisodes(25);
    const day8Items = buildSampleEpisodes(26);

    // Exact mirror of SeriesCalendarStatsView / MobileSeriesStatsCalendarModal / useSeriesWatchCalendar
    const day7CellBadgeCount = day7Items.length;
    const day8CellBadgeCount = day8Items.length;
    const monthTotalEpisodes = [day7Items, day8Items].reduce((acc, d) => acc + d.length, 0);
    const groupedDay8Sum = buildCalendarDaySeriesGroups(day8Items).reduce(
      (acc, g) => acc + g.episodeCount,
      0
    );

    expect(day7CellBadgeCount).toBe(25);
    expect(day8CellBadgeCount).toBe(26);
    expect(groupedDay8Sum).toBe(26);
    expect(monthTotalEpisodes).toBe(51);

    const modalHeader26Html = renderToStaticMarkup(
      <CalendarDayDetailModal
        isOpen={true}
        onClose={() => {}}
        dayNumber={8}
        monthName="Agosto"
        year={2026}
        itemTypeLabelSingular="episodio registrato"
        itemTypeLabelPlural="episodi registrati"
        items={day8Items}
      />
    );
    expect(modalHeader26Html).toContain('26 episodi registrati');
  });
});

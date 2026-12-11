const weekdays = [...DOW_SHORT.slice(1), DOW_SHORT[0]];
const weekdayList = new Intl.ListFormat('ca', { type: 'conjunction' });
const formatHour = hour => String(hour).padStart(2, '0') + ':00';

export function groupWeeklySlots(slots) {
  const hoursByDay = new Map(weekdays.map(day => [day, new Set()]));
  for (const { day, hour } of slots) hoursByDay.get(day)?.add(hour);
  const groups = new Map();
  for (const [day, sharedHours] of hoursByDay) {
    const hours = [...sharedHours].sort((a, b) => a - b);
    if (!hours.length) continue;
    const ranges = [];
    for (let i = 0; i < hours.length; i++) {
      const start = hours[i];
      let end = start + 1;
      while (i + 1 < hours.length && hours[i + 1] === end) { end++; i++; }
      ranges.push({
        label: `${formatHour(start)}–${formatHour(end)}`,
        period: start < 12 ? 'morning' : start < 18 ? 'afternoon' : 'evening',
      });
    }
    const key = ranges.map(range => range.label).join(', ');
    if (!groups.has(key)) groups.set(key, { days: [], ranges });
    groups.get(key).days.push(DOW_LONG[DOW_SHORT.indexOf(day)].toLocaleLowerCase('ca'));
  }
  return [...groups.values()];
}

export function weeklyScheduleList(groups) {
  return `<ul class="slot-groups" role="list">
    ${groups.map(({ days, ranges }) => {
      const label = weekdayList.format(days);
      return `<li class="slot-group">
        <span class="slot-days">${esc(label[0].toLocaleUpperCase('ca') + label.slice(1))}</span>
        <div class="slot-hours">
          ${ranges.map(({ label, period }) =>
            `<span class="slot-hour" data-period="${period}">${esc(label)}</span>`
          ).join('')}
        </div>
      </li>`;
    }).join('')}
  </ul>`;
}

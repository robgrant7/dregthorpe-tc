/*
 * DREGTHORPE TOWN COUNCIL — LIVE HIGHWAYS, BUS & CONDITIONS FEED
 *
 * Hands-off, clock-driven traffic & weather status rendered into
 * <section class="traffic-widget"></section>.
 *
 * Uses canonical road names from gis/dregthorpe.gpkg and strictly follows
 * lore/TONE.md (weather is never good: dull, overcast, drizzle, rain, sleet, windy).
 */

(function () {
  var css = [
    '.traffic-widget {',
    '  margin-bottom: 2.1rem;',
    '}',
    '.traffic-panel {',
    '  background-color: #f4f1ea;',
    '  border: 1px solid #c9c2b2;',
    '  border-top: 3px solid #2a2926;',
    '}',
    '.traffic-head {',
    '  display: flex;',
    '  flex-wrap: wrap;',
    '  justify-content: space-between;',
    '  align-items: center;',
    '  gap: 0.35rem 1rem;',
    '  padding: 0.65rem 1.05rem;',
    '  background-color: #2a2926;',
    '  color: #f4f1ea;',
    '}',
    '.traffic-head-title {',
    '  display: flex;',
    '  align-items: center;',
    '  gap: 0.5rem;',
    '  font-family: Georgia, "Times New Roman", Times, serif;',
    '  font-size: 0.96rem;',
    '  font-weight: 700;',
    '  letter-spacing: 0.02em;',
    '}',
    '.traffic-live-dot {',
    '  width: 7px;',
    '  height: 7px;',
    '  border-radius: 50%;',
    '  background-color: #c88b32;',
    '  display: inline-block;',
    '  flex: 0 0 auto;',
    '}',
    '.traffic-head-meta {',
    '  font-family: Consolas, "Courier New", monospace;',
    '  font-size: 0.71rem;',
    '  color: #cfc9bc;',
    '  text-transform: uppercase;',
    '  letter-spacing: 0.05em;',
    '}',
    '.traffic-conditions-bar {',
    '  display: flex;',
    '  flex-wrap: wrap;',
    '  justify-content: space-between;',
    '  align-items: center;',
    '  gap: 0.35rem 1rem;',
    '  padding: 0.55rem 1.05rem;',
    '  background-color: #ebe6da;',
    '  border-bottom: 1px solid #d2cab9;',
    '  font-family: Consolas, "Courier New", monospace;',
    '  font-size: 0.75rem;',
    '  color: #3a3731;',
    '}',
    '.traffic-conditions-bar strong {',
    '  color: #1b1a18;',
    '}',
    '.traffic-list {',
    '  list-style: none;',
    '  margin: 0;',
    '  padding: 0;',
    '}',
    '.traffic-row {',
    '  display: grid;',
    '  grid-template-columns: 165px 96px minmax(0, 1fr);',
    '  align-items: baseline;',
    '  gap: 0.4rem 0.85rem;',
    '  padding: 0.6rem 1.05rem;',
    '  border-bottom: 1px solid #dfd9cb;',
    '  font-size: 0.83rem;',
    '  line-height: 1.45;',
    '}',
    '.traffic-row:last-child {',
    '  border-bottom: none;',
    '}',
    '.traffic-route {',
    '  font-family: Consolas, "Courier New", monospace;',
    '  font-size: 0.77rem;',
    '  font-weight: 700;',
    '  color: #1b1a18;',
    '}',
    '.traffic-badge {',
    '  display: inline-block;',
    '  text-align: center;',
    '  padding: 0.12rem 0.42rem;',
    '  font-family: Consolas, "Courier New", monospace;',
    '  font-size: 0.67rem;',
    '  font-weight: 700;',
    '  text-transform: uppercase;',
    '  letter-spacing: 0.05em;',
    '  border: 1px solid transparent;',
    '}',
    '.traffic-badge--clear {',
    '  background-color: #e4e7e0;',
    '  border-color: #b7beb0;',
    '  color: #2f3b2e;',
    '}',
    '.traffic-badge--slow {',
    '  background-color: #f3ead3;',
    '  border-color: #c2a765;',
    '  color: #5c4310;',
    '}',
    '.traffic-badge--lights {',
    '  background-color: #f3e4d2;',
    '  border-color: #bf8a52;',
    '  color: #66350c;',
    '}',
    '.traffic-badge--delay {',
    '  background-color: #f3e0dc;',
    '  border-color: #b67067;',
    '  color: #5f1c14;',
    '}',
    '.traffic-note {',
    '  color: #36332e;',
    '}',
    '.traffic-bus-bar {',
    '  display: flex;',
    '  flex-wrap: wrap;',
    '  justify-content: space-between;',
    '  align-items: center;',
    '  gap: 0.35rem 1rem;',
    '  padding: 0.58rem 1.05rem;',
    '  background-color: #f9f7f1;',
    '  border-top: 1px solid #d2cab9;',
    '  font-size: 0.8rem;',
    '  color: #3a3731;',
    '}',
    '.traffic-bus-bar strong {',
    '  font-family: Consolas, "Courier New", monospace;',
    '  font-size: 0.76rem;',
    '  color: #1b1a18;',
    '}',
    '@media (max-width: 640px) {',
    '  .traffic-row {',
    '    grid-template-columns: 1fr auto;',
    '    gap: 0.25rem 0.65rem;',
    '  }',
    '  .traffic-note {',
    '    grid-column: 1 / -1;',
    '  }',
    '}',
    '@media print {',
    '  .traffic-widget { display: none !important; }',
    '}'
  ].join('\n');

  if (!document.getElementById('dregthorpe-traffic-styles')) {
    var styleEl = document.createElement('style');
    styleEl.id = 'dregthorpe-traffic-styles';
    styleEl.textContent = css;
    document.head.appendChild(styleEl);
  }

  function ukNow() {
    var now = new Date();
    var parts = {};
    try {
      var fmt = new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Europe/London',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        weekday: 'short',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
      });
      fmt.formatToParts(now).forEach(function (p) {
        parts[p.type] = p.value;
      });
    } catch (e) {
      parts = {
        year: String(now.getFullYear()),
        month: String(now.getMonth() + 1).padStart(2, '0'),
        day: String(now.getDate()).padStart(2, '0'),
        weekday: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][now.getDay()],
        hour: String(now.getHours()).padStart(2, '0'),
        minute: String(now.getMinutes()).padStart(2, '0')
      };
    }
    var hour = parseInt(parts.hour, 10) % 24;
    var minute = parseInt(parts.minute, 10);
    return {
      year: parseInt(parts.year, 10),
      month: parseInt(parts.month, 10),
      day: parseInt(parts.day, 10),
      weekday: parts.weekday,
      hour: hour,
      minute: minute,
      timeStr: String(hour).padStart(2, '0') + ':' + String(minute).padStart(2, '0'),
      daySeed: parseInt(parts.year + parts.month + parts.day, 10),
      slotSeed: parseInt(parts.year + parts.month + parts.day, 10) * 96 + (hour * 4 + Math.floor(minute / 15))
    };
  }

  function hashInt(n) {
    var x = (n ^ 61) ^ (n >>> 16);
    x = x + (x << 3);
    x = x ^ (x >>> 4);
    x = Math.imul(x, 0x27d4eb2d);
    x = x ^ (x >>> 15);
    return (x >>> 0);
  }

  function pick(seed, salt, arr) {
    return arr[hashInt(seed + salt * 7919) % arr.length];
  }

  function getBleakWeather(t) {
    // Weather in Dregthorpe is NEVER good: dull, very dull, overcast, rain, sleet, windy.
    var m = t.month;
    var winter = (m === 12 || m === 1 || m === 2);
    var summer = (m >= 6 && m <= 8);

    var conditions = winter
      ? ['Very dull', 'Overcast', 'Cold drizzle', 'Steady rain', 'Sleet on high ground', 'Damp & overcast', 'Hill mist', 'Windy & overcast']
      : summer
        ? ['Dull', 'Very dull', 'Overcast', 'Light drizzle', 'Close & overcast', 'Grey & breezy', 'Damp']
        : ['Dull', 'Very dull', 'Overcast', 'Light rain', 'Heavy drizzle', 'Windy & dull', 'Low cloud', 'Hill mist'];

    var cond = pick(t.slotSeed, 11, conditions);
    var baseTemp = winter ? 2 : (summer ? 12 : 6);
    var temp = baseTemp + (hashInt(t.slotSeed + 313) % 4);
    if (cond.indexOf('Sleet') !== -1 && temp > 2) temp = 1;

    var windDir = pick(t.daySeed, 23, ['W', 'SW', 'NW', 'WNW']);
    var windMph = 9 + (hashInt(t.slotSeed + 907) % 14);
    var isWet = /rain|drizzle|sleet|damp/i.test(cond);
    var isMisty = /mist|cloud/i.test(cond);

    return {
      condition: cond,
      tempC: temp,
      wind: windDir + ' ' + windMph + ' mph',
      isWet: isWet,
      isMisty: isMisty
    };
  }

  function buildTraffic(t, wx) {
    var isWeekend = (t.weekday === 'Sat' || t.weekday === 'Sun');
    var isWeekday = !isWeekend;
    var isAmPeak = isWeekday && ((t.hour === 7 && t.minute >= 30) || t.hour === 8 || (t.hour === 9 && t.minute <= 15));
    var isPmPeak = isWeekday && ((t.hour === 16 && t.minute >= 15) || t.hour === 17 || (t.hour === 18 && t.minute <= 15));
    var isLateNight = (t.hour >= 2 && t.hour < 4) || (t.hour === 4 && t.minute <= 15);
    var isFriChippy = (t.weekday === 'Fri' && ((t.hour === 16 && t.minute >= 45) || t.hour === 17 || t.hour === 18));
    var isSatMatch = (t.weekday === 'Sat' && (t.hour >= 13 && t.hour <= 16));

    var rows = [];

    // 1. A6903 Damson Way (dual carriageway)
    if (isAmPeak || isPmPeak) {
      rows.push({
        routeKey: 'A6903',
        route: 'A6903 Damson Way',
        badge: 'slow',
        label: 'Slow',
        note: pick(t.slotSeed, 101, [
          'Queuing eastbound approaching Barrow Road junction (+6 mins).',
          'Heavy traffic on both approaches to Cobble Road roundabout.',
          'Slow moving past Mire Road slip due to peak volume.'
        ])
      });
    } else if (hashInt(t.daySeed + 41) % 3 === 0 && !isLateNight) {
      rows.push({
        routeKey: 'A6903',
        route: 'A6903 Damson Way',
        badge: 'lights',
        label: 'Lane Closed',
        note: pick(t.daySeed, 102, [
          'Nearside lane coned off between Barrow Road and Mire Road for gully clearing.',
          'Single-lane running past Cobble Road; highways crew on site.'
        ])
      });
    } else {
      rows.push({
        routeKey: 'A6903',
        route: 'A6903 Damson Way',
        badge: 'clear',
        label: 'Clear',
        note: wx.isWet
          ? 'Moving normally; spray and standing water on Mire Road stretch.'
          : 'Traffic flowing normally between Barrow Road and Cobble Road.'
      });
    }

    // 2. A6716 Ironworks Road / Bridge Street
    if (hashInt(t.daySeed + 83) % 2 === 0 && !isLateNight) {
      rows.push({
        routeKey: 'A6716',
        route: 'A6716 Bridge St',
        badge: 'lights',
        label: 'Temp Lights',
        note: pick(t.daySeed, 201, [
          'Two-way temporary signals near Station Street for utility reinstatement.',
          'Temporary lights by Ironworks Road junction; short delays toward Gritstone Interchange.'
        ])
      });
    } else if (isAmPeak || isPmPeak) {
      rows.push({
        routeKey: 'A6716',
        route: 'A6716 Ironworks Rd',
        badge: 'slow',
        label: 'Slow',
        note: 'Slow past Gritstone Interchange and Wold Lane turn-off.'
      });
    } else {
      rows.push({
        routeKey: 'A6716',
        route: 'A6716 Bridge St',
        badge: 'clear',
        label: 'Clear',
        note: 'Clear across Ironworks Road, Bridge Street, and Wold Lane.'
      });
    }

    // 3. B6680 Slack Hill / Engine Lane
    if (wx.isMisty || wx.tempC <= 2) {
      rows.push({
        routeKey: 'B6680',
        route: 'B6680 Slack Hill',
        badge: 'slow',
        label: 'Caution',
        note: wx.tempC <= 2
          ? 'Surface damp and near freezing on upper Slack Hill; grit bin checked.'
          : 'Reduced visibility in low cloud between Slack Hill and Engine Lane.'
      });
    } else if (hashInt(t.slotSeed + 19) % 4 === 0 && !isLateNight) {
      rows.push({
        routeKey: 'B6680',
        route: 'B6680 Engine Lane',
        badge: 'slow',
        label: 'Slow',
        note: pick(t.slotSeed, 301, [
          'Slow-moving wagon climbing Slack Hill toward the moor.',
          'Short hold-up near Engine Lane bend while delivery lorry reverses.'
        ])
      });
    } else {
      rows.push({
        routeKey: 'B6680',
        route: 'B6680 Slack Hill',
        badge: 'clear',
        label: 'Clear',
        note: 'No reported obstructions along Slack Hill or Engine Lane.'
      });
    }

    // 4. B6404 Engine Road / Birk Road
    if (hashInt(t.daySeed + 127) % 3 === 1 && !isLateNight) {
      rows.push({
        routeKey: 'B6404',
        route: 'B6404 Engine Rd',
        badge: 'lights',
        label: 'Roadworks',
        note: pick(t.daySeed, 401, [
          'Yorkshire Water stopcock inspection near Birk Road; give-and-take in operation.',
          'Telecoms cabinet work on Engine Road approaching Hargreaves District Hospital.'
        ])
      });
    } else {
      rows.push({
        routeKey: 'B6404',
        route: 'B6404 Engine Rd',
        badge: 'clear',
        label: 'Clear',
        note: 'Running normally past Birk Road and Wagonway Road.'
      });
    }

    // 5. Local / Colliery Road / North Ward
    if (isLateNight) {
      rows.push({
        routeKey: 'Colliery Road',
        route: 'Colliery Rd / North',
        badge: 'clear',
        label: 'Clear',
        note: 'Roads quiet. Unmarked utility van parked near Winding House Row (no obstruction).'
      });
    } else if (isFriChippy) {
      rows.push({
        routeKey: 'Colliery Road',
        route: 'Colliery Road',
        badge: 'slow',
        label: 'Slow',
        note: 'Parked cars narrowing carriageway outside Colliery Road Fisheries.'
      });
    } else if (isSatMatch) {
      rows.push({
        routeKey: 'Colliery Road',
        route: 'Colliery Road',
        badge: 'slow',
        label: 'Busy',
        note: 'Matchday parking along Colliery Road and Pitman Road.'
      });
    } else if (wx.isWet) {
      rows.push({
        routeKey: 'Colliery Road',
        route: 'Colliery Road',
        badge: 'slow',
        label: 'Surface Water',
        note: 'Standing water outside Leisure Centre car park entrance and Quarry Hill dip.'
      });
    } else {
      rows.push({
        routeKey: 'Colliery Road',
        route: 'Colliery Road',
        badge: 'clear',
        label: 'Clear',
        note: 'Clear past High Street, Market Street, and Wharf Street.'
      });
    }

    // No. 47 bus from Gritstone Interchange
    var busStatus;
    if (t.hour < 6 || (t.hour === 22 && t.minute > 42) || t.hour >= 23) {
      busStatus = 'No. 47 (Gritstone Interchange → Barnsley): First service 06:12.';
    } else {
      var nextMin = t.minute < 12 ? 12 : (t.minute < 42 ? 42 : 12);
      var nextHour = (t.minute >= 42) ? (t.hour + 1) : t.hour;
      var depStr = String(nextHour).padStart(2, '0') + ':' + String(nextMin).padStart(2, '0');
      var delayMins = (isAmPeak || isPmPeak) ? (5 + (hashInt(t.slotSeed + 55) % 6)) : (wx.isWet ? (2 + (hashInt(t.slotSeed + 77) % 4)) : (hashInt(t.slotSeed + 99) % 3));
      var delayText = delayMins > 0 ? ('Running ' + delayMins + ' min late past Station Street') : 'Operating to timetable';
      busStatus = 'No. 47 (Gritstone Interchange → Barnsley): Next ' + depStr + ' · ' + delayText;
    }

    return { rows: rows, busStatus: busStatus };
  }

  function esc(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function renderAll() {
    var slots = document.querySelectorAll('.traffic-widget');
    if (!slots.length) return;

    var t = ukNow();
    var wx = getBleakWeather(t);
    var traffic = buildTraffic(t, wx);

    var rowsHtml = traffic.rows.map(function (r) {
      return (
        '<li class="traffic-row">' +
          '<span class="traffic-route">' + esc(r.route) + '</span>' +
          '<span class="traffic-badge traffic-badge--' + esc(r.badge) + '">' + esc(r.label) + '</span>' +
          '<span class="traffic-note">' + esc(r.note) + '</span>' +
        '</li>'
      );
    }).join('');

    var html =
      '<div class="traffic-panel">' +
        '<div class="traffic-head">' +
          '<span class="traffic-head-title"><span class="traffic-live-dot" aria-hidden="true"></span>Dregthorpe Highways &amp; Conditions</span>' +
          '<span class="traffic-head-meta">Updated ' + esc(t.timeStr) + ' UK &middot; ' + esc(t.weekday) + '</span>' +
        '</div>' +
        '<div class="traffic-conditions-bar">' +
          '<span><strong>Conditions:</strong> ' + esc(wx.condition) + ' &middot; ' + esc(wx.tempC) + '&deg;C</span>' +
          '<span><strong>Wind:</strong> ' + esc(wx.wind) + '</span>' +
        '</div>' +
        '<ul class="traffic-list">' + rowsHtml + '</ul>' +
        '<div class="traffic-bus-bar">' +
          '<span><strong>Bus:</strong> ' + esc(traffic.busStatus) + '</span>' +
        '</div>' +
      '</div>';

    slots.forEach(function (slot) {
      slot.innerHTML = html;
    });
  }

  window.DREGTHORPE_TRAFFIC_API = {
    getLiveStatus: function () {
      var t = ukNow();
      var wx = getBleakWeather(t);
      var traffic = buildTraffic(t, wx);
      return {
        time: t,
        weather: wx,
        rows: traffic.rows,
        busStatus: traffic.busStatus
      };
    }
  };

  renderAll();
  window.setInterval(renderAll, 60000);
})();

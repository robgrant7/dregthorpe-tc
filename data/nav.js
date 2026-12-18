/*
 * DREGTHORPE TOWN COUNCIL — SHARED RESPONSIVE NAVIGATION
 *
 * Single source of truth for the primary navigation bar across all pages.
 * - Desktop (> 640px): single clean row with concise labels
 * - Mobile (<= 640px): compact bar showing current section + collapsible Menu button
 */

(function () {
  // Google Analytics 4 (GA4) — site-wide measurement on dregthorpetowncouncil.org.uk
  var GA_ID = 'G-T7R0MVWQYW';
  if (GA_ID && !window.__dregthorpeGaLoaded) {
    window.__dregthorpeGaLoaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('js', new Date());
    window.gtag('config', GA_ID);
    var gaScript = document.createElement('script');
    gaScript.async = true;
    gaScript.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(GA_ID);
    document.head.appendChild(gaScript);
  }

  // Update this single URL after deploying `lore-explorer/` with `npx wrangler deploy`
  var LORE_EXPLORER_URL = 'https://dregthorpe-lore-explorer.workers.dev';

  var navItems = [
    { href: 'index.html', label: 'Home', fullLabel: 'Home', match: ['index.html', ''] },
    { href: 'news.html', label: 'News', fullLabel: 'Local News', match: ['news.html'] },
    { href: 'councillors.html', label: 'Councillors', fullLabel: 'Councillors', match: ['councillors.html'] },
    { href: 'minutes.html', label: 'Minutes', fullLabel: 'Council Minutes', match: ['minutes.html'] },
    { href: 'noticeboard.html', label: 'Noticeboard', fullLabel: 'Community Noticeboard', match: ['noticeboard.html'] },
    { href: 'directory.html', label: 'Traders', fullLabel: 'Local Traders Directory', match: ['directory.html'] },
    { href: 'map.html', label: 'Map', fullLabel: 'Parish Map', match: ['map.html'] },
    { href: 'report-it.html', label: 'Report-It', fullLabel: 'Report-It Fault Ledger', match: ['report-it.html'] },
    { href: 'policing.html', label: 'Policing', fullLabel: 'Neighbourhood Policing', match: ['policing.html'] },
    {
      href: 'whats-on.html',
      label: "What's On",
      fullLabel: "What's On",
      match: ['whats-on.html', 'leisure-centre.html', 'mince-museum.html', 'mince-museum-events.html']
    }
  ];

  var path = (window.location.pathname || '').split('/').pop().toLowerCase();
  var activeItem = navItems.find(function (item) {
    return item.match.indexOf(path) !== -1;
  }) || navItems[0];

  var css = [
    '.council-nav {',
    '  background-color: #2a2926;',
    '  border-bottom: 3px solid #9e8249;',
    '  padding: 0 1.4rem;',
    '}',
    '.council-nav-mobile-bar {',
    '  display: none;',
    '}',
    '.council-nav ul {',
    '  list-style: none;',
    '  margin: 0;',
    '  padding: 0;',
    '  display: flex;',
    '  flex-wrap: nowrap;',
    '  justify-content: flex-start;',
    '}',
    '.council-nav li {',
    '  border-right: 1px solid #3c3a35;',
    '  flex: 0 0 auto;',
    '}',
    '.council-nav li:first-child {',
    '  border-left: 1px solid #3c3a35;',
    '}',
    '.council-nav a {',
    '  display: block;',
    '  padding: 0.65rem 0.62rem;',
    '  font-size: 0.8rem;',
    '  color: #dedad0;',
    '  text-decoration: none;',
    '  letter-spacing: 0.02em;',
    '  white-space: nowrap;',
    '}',
    '.council-nav a:hover {',
    '  background-color: #3a3833;',
    '  color: #ffffff;',
    '}',
    '.council-nav a[aria-current="page"] {',
    '  background-color: #6e261d;',
    '  color: #faf8f3;',
    '  font-weight: 600;',
    '}',
    '@media (max-width: 800px) {',
    '  .council-nav {',
    '    padding: 0;',
    '  }',
    '  .council-nav-mobile-bar {',
    '    display: flex;',
    '    align-items: center;',
    '    justify-content: space-between;',
    '    padding: 0.55rem 1.25rem;',
    '    background-color: #2a2926;',
    '  }',
    '  .council-nav-current {',
    '    font-size: 0.84rem;',
    '    font-weight: 600;',
    '    color: #faf8f3;',
    '    letter-spacing: 0.02em;',
    '  }',
    '  .council-nav-toggle {',
    '    display: inline-flex;',
    '    align-items: center;',
    '    gap: 0.45rem;',
    '    background-color: #3a3833;',
    '    color: #faf8f3;',
    '    border: 1px solid #57534b;',
    '    padding: 0.36rem 0.72rem;',
    '    font-family: inherit;',
    '    font-size: 0.78rem;',
    '    font-weight: 600;',
    '    text-transform: uppercase;',
    '    letter-spacing: 0.05em;',
    '    cursor: pointer;',
    '  }',
    '  .council-nav-toggle:hover {',
    '    background-color: #6e261d;',
    '    border-color: #4f1a13;',
    '  }',
    '  .council-nav ul {',
    '    display: none;',
    '    flex-direction: column;',
    '    border-top: 1px solid #3c3a35;',
    '  }',
    '  .council-nav.is-open ul {',
    '    display: flex;',
    '  }',
    '  .council-nav li,',
    '  .council-nav li:first-child {',
    '    border-left: none;',
    '    border-right: none;',
    '    border-bottom: 1px solid #3c3a35;',
    '  }',
    '  .council-nav li:last-child {',
    '    border-bottom: none;',
    '  }',
    '  .council-nav a {',
    '    padding: 0.75rem 1.25rem;',
    '    font-size: 0.9rem;',
    '  }',
    '}',
    '@media print {',
    '  .council-nav { display: none !important; }',
    '}',
    '.council-fiction-disclaimer {',
    '  margin-top: 0.7rem;',
    '  padding-top: 0.65rem;',
    '  border-top: 1px solid #35332e;',
    '  font-size: 0.72rem;',
    '  line-height: 1.5;',
    '  color: #8f8a7e;',
    '}',
    '.council-clerk-link {',
    '  margin-top: 0.4rem;',
    '  font-size: 0.7rem;',
    '  color: #7c776c;',
    '}',
    '.council-clerk-link a {',
    '  color: #9f9a8d;',
    '  text-decoration: none;',
    '  border-bottom: 1px dotted #5a564d;',
    '}',
    '.council-clerk-link a:hover {',
    '  color: #dedad0;',
    '  border-bottom-color: #dedad0;',
    '}',
    '.header-subscribe-badge {',
    '  display: inline-flex;',
    '  align-items: center;',
    '  gap: 0.35rem;',
    '  padding: 0.2rem 0.65rem;',
    '  background-color: #6e261d;',
    '  color: #faf8f3;',
    '  border: 1px solid #9e8249;',
    '  font-size: 0.74rem;',
    '  font-weight: 600;',
    '  letter-spacing: 0.02em;',
    '  text-decoration: none;',
    '  white-space: nowrap;',
    '  flex-shrink: 0;',
    '}',
    '.header-subscribe-badge:hover {',
    '  background-color: #843025;',
    '  color: #ffffff;',
    '}'
  ].join('\n');

  if (!document.getElementById('dregthorpe-nav-styles')) {
    var styleEl = document.createElement('style');
    styleEl.id = 'dregthorpe-nav-styles';
    styleEl.textContent = css;
    document.head.appendChild(styleEl);
  }

  var navs = document.querySelectorAll('nav.council-nav');
  navs.forEach(function (nav) {
    var linksHtml = navItems.map(function (item) {
      var isCurrent = item.href === activeItem.href;
      var attr = isCurrent ? ' aria-current="page"' : '';
      return '<li><a href="' + item.href + '"' + attr + '>' + item.label + '</a></li>';
    }).join('');

    nav.innerHTML =
      '<div class="council-nav-mobile-bar">' +
        '<span class="council-nav-current">' + activeItem.fullLabel + '</span>' +
        '<button type="button" class="council-nav-toggle" aria-expanded="false" aria-label="Toggle navigation menu">' +
          '<span aria-hidden="true">&#9776;</span> Menu' +
        '</button>' +
      '</div>' +
      '<ul>' + linksHtml + '</ul>';

    var btn = nav.querySelector('.council-nav-toggle');
    if (btn) {
      btn.addEventListener('click', function () {
        var open = nav.classList.toggle('is-open');
        btn.setAttribute('aria-expanded', open ? 'true' : 'false');
        btn.innerHTML = open
          ? '<span aria-hidden="true">&times;</span> Close'
          : '<span aria-hidden="true">&#9776;</span> Menu';
      });
    }
  });

  // Inject prominent Subscribe badge into top header utility bar on every page
  var utilityBars = document.querySelectorAll('.gov-utility-inner');
  utilityBars.forEach(function (bar) {
    if (bar.querySelector('.header-subscribe-badge')) return;
    var badge = document.createElement('a');
    badge.className = 'header-subscribe-badge';
    badge.href = 'https://dregthorpe.substack.com/subscribe';
    badge.target = '_blank';
    badge.rel = 'noopener noreferrer';
    badge.innerHTML = '&#9993; Subscribe to The Chronicle';
    bar.appendChild(badge);
  });

  // Inject plain-English fictional/satire disclaimer & quiet Clerk's Portal link into every page footer
  var footers = document.querySelectorAll('footer.council-footer');
  footers.forEach(function (footer) {
    if (footer.querySelector('.council-fiction-disclaimer')) return;
    var p = document.createElement('p');
    p.className = 'council-fiction-disclaimer';
    p.textContent =
      'Disclaimer: Dregthorpe, North Daleshire, Dregthorpe Town Council, North Daleshire Constabulary, and all residents, councillors, businesses, notices, and reports on this website are works of fiction and satire. This is not a real UK local authority, police service, or public body; any resemblance to real persons (living or dead) or places is coincidental. Telephone numbers use Ofcom-reserved drama ranges (01632 960xxx / 07700 900xxx). On-site interactive forms do not store or transmit personal data.';
    footer.appendChild(p);

    if (LORE_EXPLORER_URL) {
      var clerkP = document.createElement('p');
      clerkP.className = 'council-clerk-link';
      var a = document.createElement('a');
      a.href = LORE_EXPLORER_URL;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = "Town Clerk's Portal (Authorised Sign-In)";
      clerkP.appendChild(a);
      footer.appendChild(clerkP);
    }
  });
})();

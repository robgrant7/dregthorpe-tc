/*
 * DREGTHORPE TOWN COUNCIL — OFFICIAL SITE SPONSOR ADVERT
 *
 * Shared component rendered into <section class="sponsor-section">
 * across index.html, councillors.html, minutes.html, noticeboard.html, and whats-on.html.
 */

(function () {
  var css = [
    '.sponsor-section {',
    '  padding: 1.65rem 2.25rem 2.15rem;',
    '  background-color: #e9e4d7;',
    '  border-top: 1px solid #d6d1c6;',
    '}',
    '.sponsor-disclaimer {',
    '  display: flex;',
    '  justify-content: space-between;',
    '  align-items: baseline;',
    '  gap: 0.5rem 1rem;',
    '  margin-bottom: 0.6rem;',
    '  font-size: 0.69rem;',
    '  text-transform: uppercase;',
    '  letter-spacing: 0.08em;',
    '  color: #66635c;',
    '}',
    '.brisps-ad {',
    '  background-color: #1c1a17;',
    '  border: 1px solid #1c1a17;',
    '  box-shadow: 0 2px 10px rgba(27, 26, 24, 0.14);',
    '  overflow: hidden;',
    '  color: #f4eee1;',
    '}',
    '.brisps-ad-media {',
    '  position: relative;',
    '  background-color: #141210;',
    '  border-bottom: 3px solid #9e8249;',
    '}',
    '.brisps-ad-media img {',
    '  display: block;',
    '  width: 100%;',
    '  aspect-ratio: 16 / 9;',
    '  object-fit: cover;',
    '  object-position: center;',
    '}',
    '.brisps-ad-content {',
    '  padding: 1.2rem 1.55rem 1.3rem;',
    '  background-color: #1e1c18;',
    '}',
    '.brisps-ad-top {',
    '  display: flex;',
    '  flex-wrap: wrap;',
    '  justify-content: space-between;',
    '  align-items: baseline;',
    '  gap: 0.3rem 1rem;',
    '  margin-bottom: 0.45rem;',
    '}',
    '.brisps-ad-title {',
    '  margin: 0;',
    '  font-family: Georgia, "Times New Roman", Times, serif;',
    '  font-size: 1.48rem;',
    '  line-height: 1.15;',
    '  letter-spacing: 0.02em;',
    '  color: #faf5e8;',
    '}',
    '.brisps-ad-est {',
    '  font-size: 0.72rem;',
    '  font-weight: 600;',
    '  text-transform: uppercase;',
    '  letter-spacing: 0.1em;',
    '  color: #cbb279;',
    '}',
    '.brisps-ad-lead {',
    '  margin: 0 0 0.9rem;',
    '  font-size: 0.88rem;',
    '  line-height: 1.55;',
    '  color: #d8d1c2;',
    '}',
    '.brisps-ad-footer {',
    '  padding-top: 0.75rem;',
    '  border-top: 1px solid #35312a;',
    '  display: flex;',
    '  flex-wrap: wrap;',
    '  justify-content: space-between;',
    '  gap: 0.3rem 1.25rem;',
    '  font-size: 0.78rem;',
    '  color: #b7ae9c;',
    '}',
    '.brisps-ad-footer strong {',
    '  color: #efe7d6;',
    '}',
    '@media (max-width: 640px) {',
    '  .sponsor-section {',
    '    padding: 1.35rem 1.25rem 1.75rem;',
    '  }',
    '  .brisps-ad-content {',
    '    padding: 1rem 1.1rem 1.15rem;',
    '  }',
    '  .brisps-ad-title {',
    '    font-size: 1.25rem;',
    '  }',
    '}',
    '@media print {',
    '  .sponsor-section { display: none !important; }',
    '}'
  ].join('\n');

  if (!document.getElementById('keith-brisps-styles')) {
    var styleEl = document.createElement('style');
    styleEl.id = 'keith-brisps-styles';
    styleEl.textContent = css;
    document.head.appendChild(styleEl);
  }

  var html =
    '<div class="sponsor-disclaimer">' +
      '<span>Official Website Sponsor &mdash; Paid Local Advertisement</span>' +
      '<span>Council Endorsement Not Implied</span>' +
    '</div>' +
    '<div class="brisps-ad">' +
      '<div class="brisps-ad-media">' +
        '<img src="images/brisps-advert.jpg" alt="Keith Brisps Beef Crisps packets on a wooden pub bar beside a bowl of hand-cooked crisps">' +
      '</div>' +
      '<div class="brisps-ad-content">' +
        '<div class="brisps-ad-top">' +
          '<h2 class="brisps-ad-title">Keith Brisps\' Beef Crisps</h2>' +
          '<span class="brisps-ad-est">Hand-Cooked in Dregthorpe &middot; Est. 1974</span>' +
        '</div>' +
        '<p class="brisps-ad-lead">' +
          'Traditional thick-cut potato crisps made at Old Foundry Yard. Available in Beef, Roast Beef, and Ready Salted at local pubs, working men\'s clubs, and independent shops across Dregthorpe.' +
        '</p>' +
        '<div class="brisps-ad-footer">' +
          '<span><strong>Factory &amp; Trade Counter:</strong> Unit 4, Old Foundry Yard, Dregthorpe</span>' +
          '<span>Pub &amp; club wholesale cases available</span>' +
        '</div>' +
      '</div>' +
    '</div>';

  var slots = document.querySelectorAll('.sponsor-section');
  slots.forEach(function (slot) {
    slot.innerHTML = html;
  });

  // Inject site-wide Parish Mailing List (Substack) strip above .council-footer
  var footer = document.querySelector('.council-footer');
  if (footer && !document.getElementById('dregthorpe-substack-strip')) {
    var subCss = [
      '.parish-dispatch-strip {',
      '  padding: 1.35rem 2.25rem;',
      '  background-color: #f4f1ea;',
      '  border-top: 2px solid #9e8249;',
      '  border-bottom: 1px solid #d6d1c6;',
      '  color: #1b1a18;',
      '}',
      '.parish-dispatch-kicker {',
      '  font-family: Consolas, "Courier New", monospace;',
      '  font-size: 0.72rem;',
      '  text-transform: uppercase;',
      '  letter-spacing: 0.06em;',
      '  color: #6e261d;',
      '  margin-bottom: 0.25rem;',
      '}',
      '.parish-dispatch-title {',
      '  margin: 0 0 0.35rem;',
      '  font-family: Georgia, "Times New Roman", Times, serif;',
      '  font-size: 1.18rem;',
      '  color: #1b1a18;',
      '}',
      '.parish-dispatch-copy {',
      '  margin: 0 0 0.85rem;',
      '  font-size: 0.85rem;',
      '  color: #474540;',
      '  line-height: 1.5;',
      '}',
      '.parish-dispatch-form {',
      '  display: flex;',
      '  flex-wrap: wrap;',
      '  gap: 0.55rem;',
      '  align-items: center;',
      '}',
      '.parish-dispatch-form input[type="email"] {',
      '  flex: 1 1 220px;',
      '  padding: 0.5rem 0.7rem;',
      '  font-size: 0.86rem;',
      '  border: 1px solid #b8b2a4;',
      '  background-color: #faf8f3;',
      '  color: #1b1a18;',
      '}',
      '.parish-dispatch-form button {',
      '  padding: 0.52rem 1.05rem;',
      '  background-color: #6e261d;',
      '  color: #faf8f3;',
      '  border: 1px solid #4f1a13;',
      '  font-size: 0.84rem;',
      '  font-weight: 600;',
      '  cursor: pointer;',
      '}',
      '.parish-dispatch-form button:hover { background-color: #4f1a13; }',
      '.parish-dispatch-link {',
      '  margin: 0.55rem 0 0;',
      '  font-size: 0.76rem;',
      '  color: #66635c;',
      '}',
      '.parish-dispatch-link a { color: #6e261d; text-decoration: none; font-weight: 600; }',
      '.parish-dispatch-link a:hover { text-decoration: underline; }',
      '@media (max-width: 640px) { .parish-dispatch-strip { padding-left: 1.15rem; padding-right: 1.15rem; } }'
    ].join('\n');

    if (!document.getElementById('dregthorpe-substack-style')) {
      var subStyle = document.createElement('style');
      subStyle.id = 'dregthorpe-substack-style';
      subStyle.textContent = subCss;
      document.head.appendChild(subStyle);
    }

    var strip = document.createElement('section');
    strip.id = 'dregthorpe-substack-strip';
    strip.className = 'parish-dispatch-strip';
    strip.setAttribute('aria-label', 'Parish mailing list subscription');
    strip.innerHTML =
      '<div class="parish-dispatch-kicker">Official Parish Mailing List &middot; Free Email Dispatch</div>' +
      '<h2 class="parish-dispatch-title">Subscribe to The Dregthorpe Chronicle</h2>' +
      '<p class="parish-dispatch-copy">Receive monthly parish dispatches, local news, council minutes, and community notices straight to your inbox via Substack.</p>' +
      '<form class="parish-dispatch-form" id="dregthorpe-substack-form">' +
        '<input type="email" id="dregthorpe-substack-email" placeholder="Enter your email address..." aria-label="Email address" required>' +
        '<button type="submit">Subscribe Free</button>' +
      '</form>' +
      '<p class="parish-dispatch-link">Published on <a href="https://dregthorpe.substack.com/" target="_blank" rel="noopener">dregthorpe.substack.com &rarr;</a> &middot; Unsubscribe anytime.</p>';

    footer.parentNode.insertBefore(strip, footer);

    var form = document.getElementById('dregthorpe-substack-form');
    if (form) {
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        var input = document.getElementById('dregthorpe-substack-email');
        var email = input ? input.value.trim() : '';
        var url = 'https://dregthorpe.substack.com/subscribe' + (email ? '?email=' + encodeURIComponent(email) : '');
        window.open(url, '_blank', 'noopener');
      });
    }
  }
})();

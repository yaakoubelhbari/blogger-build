onReady(function () {
  var homeEl = document.querySelector('.home');
  if (!homeEl) return;

  var copyButtons = homeEl.querySelectorAll('[data-copy-text]');
  var copyStatusEl = document.getElementById('bb-copy-status');
  copyButtons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = btn.getAttribute('data-copy-text') || '';
      if (!text) return;
      var labelSpan = btn.querySelector('span');
      var originalLabel = btn.getAttribute('data-original-label') || (labelSpan ? labelSpan.textContent : '');
      if (!btn.getAttribute('data-original-label')) {
        btn.setAttribute('data-original-label', originalLabel);
      }

      copyTextToClipboard(text)
        .then(function () {
          if (labelSpan) labelSpan.textContent = 'Copied';
          if (copyStatusEl) copyStatusEl.textContent = 'Copied command: ' + text;
          clearTimeout(btn._copyTimer);
          btn._copyTimer = setTimeout(function () {
            if (labelSpan) labelSpan.textContent = originalLabel;
          }, 1800);
        })
        .catch(function () {
          if (copyStatusEl) {
            copyStatusEl.textContent = 'Copy unavailable in this browser. Please select and copy manually.';
          }
        });
    });
  });
});

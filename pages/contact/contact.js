onReady(function () {
  var appEl = document.getElementById('ct-app');
  if (!appEl) return;

  var addressTextEl = document.getElementById('ct-address-text');
  var copyAddressBtn = document.getElementById('ct-copy-address');
  var statusEl = document.getElementById('ct-status');

  if (copyAddressBtn) {
    copyAddressBtn.addEventListener('click', function () {
      var businessAddress = addressTextEl ? addressTextEl.textContent.trim() : '';
      if (!businessAddress) return;
      var labelSpan = copyAddressBtn.querySelector('span');
      var originalText = copyAddressBtn.getAttribute('data-original-label') || (labelSpan ? labelSpan.textContent : '');
      if (!copyAddressBtn.getAttribute('data-original-label')) {
        copyAddressBtn.setAttribute('data-original-label', originalText);
      }

      copyTextToClipboard(businessAddress)
        .then(function () {
          if (labelSpan) labelSpan.textContent = 'Copied';
          if (statusEl) statusEl.textContent = 'Physical address copied to clipboard.';
          clearTimeout(copyAddressBtn._copyTimer);
          copyAddressBtn._copyTimer = setTimeout(function () {
            if (labelSpan) labelSpan.textContent = originalText;
          }, 1800);
        })
        .catch(function () {
          if (statusEl) {
            statusEl.textContent = 'Copy unavailable in this browser. Please select and copy manually.';
          }
        });
    });
  }
});

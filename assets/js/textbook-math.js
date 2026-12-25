/* Render TeX before Markdown can consume its backslashes. Keep Docsify's own
 * Markdown lexer intact, because the search plugin relies on its token format.
 */
(function (global) {
  'use strict';
  function renderMath(source, renderer) {
    if (!renderer) return source;
    return source.split(/(^[ \t]*```[^\n]*\n[\s\S]*?^[ \t]*```[^\n]*$|^[ \t]*~~~[^\n]*\n[\s\S]*?^[ \t]*~~~[^\n]*$|`+[^`\n]*`+)/gm).map(function (part) {
      if (/^[ \t]*```|^[ \t]*~~~|^`/.test(part)) return part;
      return part.replace(/\$\$([\s\S]+?)\$\$|(?<!\\)\$((?:\\.|[^$\\\n])+)\$/g, function (_, block, inline) {
        var display = block !== undefined;
        var html = renderer.renderToString((display ? block : inline).trim(), {
          displayMode: display, throwOnError: false, trust: false, output: 'htmlAndMathml'
        });
        return display ? '\n<div class="textbook-math-display">' + html + '</div>\n' : html;
      });
    }).join('');
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = { renderMath: renderMath };
  if (typeof document === 'undefined') return;
  global.$docsify = global.$docsify || {};
  global.$docsify.plugins = (global.$docsify.plugins || []).concat(function (hook) {
    hook.beforeEach(function (markdown) { return renderMath(markdown, global.katex); });
  });
})(typeof window !== 'undefined' ? window : globalThis);

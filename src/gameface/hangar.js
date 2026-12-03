function Empty() { return null; }

export default {
    plugin: async function () {
        var stopped = false, dispose = null, script = null, css = null;
        return {
            init: async function () {
                var doc = window.document;
                try {
                    if (!window.DGI || !window.DGI.engineModel) {
                        script = loadAsset(doc, 'script', runtimeURL, doc.head);
                        var loaded = await script.ready;
                        script.remove();
                        if (!loaded || stopped || !window.DGI || !window.DGI.engineModel) { return Empty; }
                    }
                    css = loadAsset(doc, 'link', cssURL, doc.head);
                    if (await css.ready && !stopped) {
                        dispose = mount(window, window.DGI.engineModel.createModelSource(window,
                            {mode: 'subview', marker: marker}));
                    }
                } catch (error) {
                    if (css) { css.remove(); }
                    if (window.console && window.console.warn) { window.console.warn('[SessionStats] widget unavailable'); }
                }
                return Empty;
            },
            destroy: async function () {
                stopped = true;
                if (dispose) { dispose(); dispose = null; }
                if (script) { script.remove(); }
                if (css) { css.remove(); }
            }
        };
    }
};

// SuiteHost PLUGIN.vst3 RESULT.json : loads the plugin, plays it 100 blocks, opens its window and keeps it open 12 seconds.
#include <juce_audio_processors/juce_audio_processors.h>

struct App : juce::JUCEApplication
{
    const juce::String getApplicationName() override { return "SuiteHost"; }
    const juce::String getApplicationVersion() override { return "1.0"; }
    void write (const juce::String& key, const juce::var& v) { o->setProperty (key, v); out.replaceWithText (juce::JSON::toString (juce::var (o.get()))); }
    void stop (const juce::String& why) { write ("error", why); setApplicationReturnValue (1); quit(); }
    void initialise (const juce::String&) override
    {
        const auto a = getCommandLineParameterArray(); if (a.size() < 2) { quit(); return; }
        out = juce::File (a[1].unquoted()); write ("stage", "scan");
        juce::OwnedArray<juce::PluginDescription> d; vst3.findAllTypesForFile (d, a[0].unquoted()); juce::String e;
        if (d.isEmpty()) { stop ("the host finds no plugin in the file"); return; }
        write ("name", d[0]->name); write ("version", d[0]->version); write ("maker", d[0]->manufacturerName); write ("synth", d[0]->isInstrument); write ("stage", "load");
        p = vst3.createInstanceFromDescription (*d[0], 48000, 512, e); if (p == nullptr) { stop ("does not load: " + e); return; }
        write ("params", p->getParameters().size()); write ("latency", p->getLatencySamples()); write ("stage", "play");
        p->enableAllBuses(); p->prepareToPlay (48000, 512);
        juce::AudioBuffer<float> b (juce::jmax (1, p->getTotalNumInputChannels(), p->getTotalNumOutputChannels()), 512); juce::MidiBuffer m; juce::Random r (87); bool bad = false; float peak = 0;
        const auto t0 = juce::Time::getMillisecondCounterHiRes();
        for (int k = 0; k < 100; ++k)
        {
            m.clear(); if (k == 2) m.addEvent (juce::MidiMessage::noteOn (1, 60, 0.8f), 0); if (k == 70) m.addEvent (juce::MidiMessage::noteOff (1, 60), 0);
            for (int c = 0; c < b.getNumChannels(); ++c) for (int i = 0; i < 512; ++i) b.setSample (c, i, (r.nextFloat() - 0.5f) * 0.2f);
            p->processBlock (b, m);
            for (int c = 0; c < juce::jmin (2, p->getTotalNumOutputChannels()); ++c) for (int i = 0; i < 512; ++i) { const float x = b.getSample (c, i); if (! std::isfinite (x)) bad = true; else peak = juce::jmax (peak, std::abs (x)); }
        }
        write ("cpu_percent", 100.0 * (juce::Time::getMillisecondCounterHiRes() - t0) / (100 * 512 / 48.0)); write ("peak", peak); write ("nan", bad); write ("stage", "window");
        auto* ed = p->createEditorIfNeeded(); if (ed == nullptr) { stop ("has no window"); return; }
        write ("generic", dynamic_cast<juce::GenericAudioProcessorEditor*> (ed) != nullptr); write ("w", ed->getWidth()); write ("h", ed->getHeight()); write ("resizable", ed->isResizable());
        const auto s = juce::Desktop::getInstance().getDisplays().getPrimaryDisplay(); if (s != nullptr) { write ("screen", s->totalArea.toString()); write ("scale", s->scale); }
        w = std::make_unique<juce::DocumentWindow> ("SuiteHost", juce::Colours::black, 0); w->setUsingNativeTitleBar (false); w->setTitleBarHeight (0);
        w->setContentOwned (ed, true); w->setTopLeftPosition (0, 0); w->setAlwaysOnTop (true); w->setVisible (true); w->toFront (true); write ("stage", "open");
        juce::Timer::callAfterDelay (12000, [this] { write ("w2", w->getWidth()); write ("h2", w->getHeight()); w.reset(); write ("stage", "closed"); p.reset(); write ("stage", "done"); quit(); });
    }
    void shutdown() override { w.reset(); p.reset(); }
    juce::File out; juce::DynamicObject::Ptr o { new juce::DynamicObject() }; juce::VST3PluginFormat vst3;
    std::unique_ptr<juce::AudioPluginInstance> p; std::unique_ptr<juce::DocumentWindow> w;
};
START_JUCE_APPLICATION (App)

# CT-079 - Why the notification shade stalls: the drawing thread stays on the small CPUs

Trace of five openings on image 82 (uiboost 60), 16 s, with the scheduler's events.

- SystemUI main thread: 74 images over 17 ms. In them 2.0 s running, 1.1 s asleep (about half of it waiting for the render thread), 0.3 s queued.
- SystemUI's RenderThread: 2.0 s on the small CPUs and 0.2 s on the large ones, although its effective uclamp.min is 614 and all CPUs are allowed.
- During 1.1 s of these 2.0 s at least one large CPU was idle; 0.4 s both were.
- Otherwise the large CPUs were busy with the main thread, SurfaceFlinger and RenderEngine, the garbage collector and kswapd. The trace buffer itself takes memory, so kswapd may be less in real use.
- SystemUI is already compiled with "speed".

Likely cause, not proven yet: the energy-aware choice of the CPU. Image 83 (built, not installed) has two switches for a test while running:
`debug.a31.eas` 0/1 and `debug.a31.rtmin` 0/1024. Nothing changes at the start without the file a31_boost.
Image 83 `421ca198cc70d2c5be0166538836c81faa0fbd0a4feeec86620fe8c9058499ab` differs from image 82 only in a31_66_test.rc.
Tests on Windows: the same 91 failures as before the change.

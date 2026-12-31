import unittest
from unittest.mock import patch
from lan_display import fit_geometry,layout_mode
from lan_finder import App
from lan_engine import Device


class DisplayTests(unittest.TestCase):
    def test_startup_bounds_fit_monitor_work_area(self):
        for work,scale in (((0,0,1920,1040),1.25),((1920,0,3286,728),1.5),
                           ((-1920,0,0,1040),2),((0,0,1024,728),1)):
            width,height,x,y,minimum=fit_geometry(work,scale)
            self.assertLessEqual(x+width,work[2])
            self.assertLessEqual(y+height+round(30*scale),work[3])
            self.assertGreaterEqual(x,work[0])
            self.assertLessEqual(minimum[0],width)
            self.assertLessEqual(minimum[1],height)

    def test_compact_breakpoints(self):
        self.assertTrue(layout_mode(1920,1016,1.25).compact)
        self.assertFalse(layout_mode(2560,1440,1.25).compact)
        self.assertTrue(layout_mode(1280,680,1.5).narrow)

    def prepare_case(self,app,width,height,dpi):
        app.rebuild_for_dpi(dpi)
        app.minsize(1,1)
        app.geometry(f'{width}x{height}')
        app.update()
        app.adapt_layout()
        app.update()
        app.adapt_layout()
        app.update()

    def test_multiple_sizes_preserve_visible_controls_and_connections(self):
        app=App(persist=False)
        if app._monitor_id:
            app.after_cancel(app._monitor_id)
            app._monitor_id=None
        try:
            for i in range(1,7):
                app.merge(Device(f'192.168.88.{i}',ports=[3389],evidence=['TCP response']))
            for width,height,dpi in ((1920,1016,120),(1366,700,96),(1280,680,144),
                                     (1000,600,96),(1920,1016,192)):
                with self.subTest(width=width,height=height,dpi=dpi),patch('lan_display.monitor_metrics',return_value=((0,0,width+24,height+60),dpi)):
                    self.prepare_case(app,width,height,dpi)
                    self.assertTrue(app.scan_btn.winfo_ismapped())
                    self.assertFalse(app.stop_btn.winfo_ismapped())
                    self.assertFalse(app.progress.winfo_ismapped())
                    self.assertGreaterEqual(app.tree.winfo_height(),120)
                    bbox=app.tree.bbox('192.168.88.1','action')
                    self.assertTrue(bbox)
                    self.assertLessEqual(bbox[0]+bbox[2],app.tree.winfo_width()+2)
                    last=app.tree.bbox('192.168.88.6')
                    self.assertTrue(last,'Sixth device must remain visible')
                    self.assertLessEqual(last[1]+last[3],app.tree.winfo_height(),'Six devices must fit without scrolling')
                    if width==1920 and dpi==120:
                        self.assertTrue(app.layout_refs['编辑'].winfo_ismapped() or app.layout_refs['insp_edit'].winfo_ismapped())
        finally:
            app.destroy()

    def test_dpi_rebuild_preserves_scan_state_and_selection(self):
        app=App(persist=False)
        try:
            app.merge(Device('192.168.88.28',name='Workstation',ports=[3389],evidence=['TCP response']))
            app.set_filter('computer')
            app.tree.selection_set('192.168.88.28')
            app.network_text.set('192.168.88.0/24,192.168.2.0/24')
            app.progress.configure(maximum=508,value=127)
            app.thorough.set(True)
            app.running=True
            app.set_busy(True)
            trace_count=len(app.search_text.trace_info())
            app.rebuild_for_dpi(144)
            app.update()
            self.assertEqual(app.tree.selection(),('192.168.88.28',))
            self.assertEqual(app.filter_mode,'computer')
            self.assertEqual(app.network_text.get(),'192.168.88.0/24,192.168.2.0/24')
            self.assertEqual(float(app.progress.cget('value')),127)
            self.assertEqual(app.scan_btn.cget('state'),'disabled')
            self.assertTrue(app.thorough.get())
            self.assertEqual(len(app.search_text.trace_info()),trace_count)
        finally:
            app.destroy()


if __name__=='__main__':
    unittest.main()

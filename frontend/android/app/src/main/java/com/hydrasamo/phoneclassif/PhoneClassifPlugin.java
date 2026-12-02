package com.hydrasamo.phoneclassif;

import android.app.ActivityManager;
import android.app.usage.UsageStats;
import android.app.usage.UsageStatsManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Environment;
import android.provider.Settings;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.File;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;

@CapacitorPlugin(name = "PhoneClassif")
public class PhoneClassifPlugin extends Plugin {

    @PluginMethod
    public void requestAllFilesAccess(PluginCall call) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                intent.setData(android.net.Uri.parse("package:" + getContext().getPackageName()));
                getActivity().startActivity(intent);
                call.resolve();
            } catch (Exception e) {
                Intent intent = new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION);
                getActivity().startActivity(intent);
                call.resolve();
            }
        } else {
            call.resolve();
        }
    }

    @PluginMethod
    public void requestUsageAccess(PluginCall call) {
        try {
            Intent intent = new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS);
            intent.setData(android.net.Uri.parse("package:" + getContext().getPackageName()));
            getActivity().startActivity(intent);
            call.resolve();
        } catch (Exception e) {
            Intent intent = new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS);
            getActivity().startActivity(intent);
            call.resolve();
        }
    }

    @PluginMethod
    public void scanStorage(PluginCall call) {
        JSObject ret = new JSObject();
        try {
            File root = Environment.getExternalStorageDirectory();
            List<JSObject> files = new ArrayList<>();
            scanDir(root, root, files, 0, 7, 120000);
            JSArray arr = new JSArray();
            for (JSObject f : files) arr.put(f);
            ret.put("root", root.getAbsolutePath());
            ret.put("count", files.size());
            ret.put("files", arr);
            ret.put("supported", true);
        } catch (Exception e) {
            ret.put("supported", false);
            ret.put("error", String.valueOf(e.getMessage()));
        }
        call.resolve(ret);
    }

    private void scanDir(File root, File dir, List<JSObject> out, int depth, int maxDepth, int maxItems) {
        if (depth > maxDepth || out.size() >= maxItems) return;
        File[] kids = dir.listFiles();
        if (kids == null) return;
        for (File f : kids) {
            if (out.size() >= maxItems) return;
            JSObject o = new JSObject();
            o.put("path", f.getAbsolutePath());
            o.put("parent", dir.getAbsolutePath());
            o.put("name", f.getName());
            o.put("is_dir", f.isDirectory());
            o.put("size", f.isDirectory() ? 0 : f.length());
            o.put("mtime", f.lastModified());
            out.add(o);
            if (f.isDirectory()) scanDir(root, f, out, depth + 1, maxDepth, maxItems);
        }
    }

    @PluginMethod
    public void scanApps(PluginCall call) {
        JSObject ret = new JSObject();
        try {
            PackageManager pm = getContext().getPackageManager();
            List<PackageInfo> packages = pm.getInstalledPackages(0);
            List<JSObject> apps = new ArrayList<>();
            UsageStatsManager usm = (UsageStatsManager) getContext().getSystemService(Context.USAGE_STATS_SERVICE);
            long end = System.currentTimeMillis();
            long start = end - 1000L * 60L * 60L * 24L * 30L;
            List<UsageStats> stats = Collections.emptyList();
            try {
                if (usm != null) stats = usm.queryUsageStats(UsageStatsManager.INTERVAL_BEST, start, end);
            } catch (Exception ignored) { }

            for (PackageInfo p : packages) {
                JSObject a = new JSObject();
                a.put("package", p.packageName);
                String label = p.applicationInfo != null ? String.valueOf(pm.getApplicationLabel(p.applicationInfo)) : p.packageName;
                a.put("label", label);
                boolean system = p.applicationInfo != null && ((p.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0);
                a.put("kind", system ? "system" : "user");
                a.put("version", p.versionName != null ? p.versionName : "");
                long lastUsed = 0;
                long totalTime = 0;
                for (UsageStats s : stats) {
                    if (s.getPackageName().equals(p.packageName)) {
                        lastUsed = Math.max(lastUsed, s.getLastTimeUsed());
                        totalTime = Math.max(totalTime, s.getTotalTimeInForeground());
                    }
                }
                a.put("last_used", lastUsed);
                a.put("total_time_ms", totalTime);
                a.put("launch_count", 0);
                apps.add(a);
            }
            JSArray arr = new JSArray();
            for (JSObject a : apps) arr.put(a);
            ret.put("count", apps.size());
            ret.put("apps", arr);
            ret.put("supported", true);
        } catch (Exception e) {
            ret.put("supported", false);
            ret.put("error", String.valueOf(e.getMessage()));
        }
        call.resolve(ret);
    }
}

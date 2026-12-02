using System;
using System.Diagnostics;
using System.IO;
using BepInEx.Configuration;
using UnityEngine;

namespace HsPuzzleBridge
{
    internal static class CloudReplaySync
    {
        internal const string DefaultOrigin = "https://replay-house-hidrse.pages.dev";
        internal static ConfigEntry<bool> Enabled, TrainingEnabled;
        internal static ConfigEntry<string> Origin, Proxy;
        private static float _nextScan;
        private static Process _scan;

        public static void Update()
        {
            if (Time.realtimeSinceStartup < _nextScan) return;
            _nextScan = Time.realtimeSinceStartup + 60;
            if (_scan != null)
            {
                if (!_scan.HasExited) return;
                _scan.Dispose();
                _scan = null;
            }

            if (!Enabled.Value || !Plugin.RecorderEnabled.Value) return;
            string origin = Origin.Value.Trim();
            string normalized = origin.TrimEnd('/');
            if (normalized.Length == 0 || normalized.Equals("https://hidrse.ccwu.cc", StringComparison.OrdinalIgnoreCase)
                || normalized.Equals("https://hs-replay-house.hs-replay-house.workers.dev", StringComparison.OrdinalIgnoreCase))
                origin = DefaultOrigin;
            if (!Uri.TryCreate(origin, UriKind.Absolute, out var uri)
                || (uri.Scheme != "https" && !(uri.IsLoopback && uri.Scheme == "http"))
                || uri.AbsolutePath != "/" || uri.Query.Length != 0 || uri.Fragment.Length != 0
                || uri.UserInfo.Length != 0) return;
            try
            {
                string state = Path.Combine(Plugin.DataDir, "cloud-sync.sqlite3");
                string recordings = Path.Combine(Path.GetFullPath(Plugin.Recordings), ".");
                var start = new ProcessStartInfo
                {
                    FileName = Plugin.Python,
                    Arguments = $"-m hsserver.cloud_sync \"{recordings}\" \"{state}\" \"{uri.GetLeftPart(UriPartial.Authority)}\""
                        + (TrainingEnabled.Value ? " --training" : ""),
                    WorkingDirectory = Plugin.Server,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardError = true,
                };
                if (!string.IsNullOrWhiteSpace(Proxy.Value))
                    start.EnvironmentVariables["HS_REPLAY_UPLOAD_PROXY"] = Proxy.Value.Trim();
                _scan = new Process { StartInfo = start };
                _scan.ErrorDataReceived += (_, e) => { if (e.Data != null) Plugin.Log.LogInfo("Replay House: " + e.Data); };
                _scan.Start();
                _scan.BeginErrorReadLine();
            }
            catch (Exception e)
            {
                _scan?.Dispose();
                _scan = null;
                Plugin.Log.LogWarning("Replay House: " + e.Message);
            }
        }
    }
}

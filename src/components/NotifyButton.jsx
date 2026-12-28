import { useState } from "react";
import { initializeApp, getApps } from "firebase/app";
import { getMessaging, getToken, isSupported } from "firebase/messaging";
import api from "../api/api";

export default function NotifyButton() {
  const [message, setMessage] = useState("");

  const enable = async () => {
    try {
      if (!(await isSupported())) {
        return setMessage("Push isn't supported here. On iPhone, add the app to your Home Screen first.");
      }
      if ((await Notification.requestPermission()) !== "granted") {
        return setMessage("Notifications are blocked. You can allow them in browser settings.");
      }
      const code = window.prompt("Alert access code");
      if (!code) return;
      const app = getApps()[0] || initializeApp(JSON.parse(import.meta.env.VITE_FIREBASE_CONFIG));
      await navigator.serviceWorker.register("/sw.js");
      const token = await getToken(getMessaging(app), {
        vapidKey: import.meta.env.VITE_FIREBASE_VAPID_KEY,
        serviceWorkerRegistration: await navigator.serviceWorker.ready,
      });
      await api.post("/devices", { token }, { headers: { "X-Access-Code": code } });
      setMessage("Alerts are on for this device.");
    } catch (error) {
      console.error(error);
      setMessage(error.response?.data?.error || `Alerts failed: ${error.message}`);
    }
  };

  return (
    <div>
      <button className="sa-ghost" onClick={enable}>Turn on phone alerts</button>
      <p>{message}</p>
    </div>
  );
}

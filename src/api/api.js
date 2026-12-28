import axios from "axios";

// Make sure this matches the port your Flask app.py is running on
// Set VITE_API_URL to the Render URL in Vercel; falls back to local Flask

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:5000";

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 180000,
  headers: { "ngrok-skip-browser-warning": "1" },
});

export const checkBackendStatus = async () => {
  const response = await api.get("/");
  return response.data;
};

export const uploadVideo = async (file) => {
  const formData = new FormData();
  formData.append("video", file);

  const response = await api.post("/upload", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });

  return response.data;
};

export default api;

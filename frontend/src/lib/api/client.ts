import axios from "axios";

const baseURL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";
const wsBase = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000";

export const api = axios.create({ baseURL });

export const openSocket = (path: string) => new WebSocket(`${wsBase}${path}`);

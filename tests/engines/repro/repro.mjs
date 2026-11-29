// The Node SDK in offline local evaluation, on the environment document of a self-hosted Flagsmith 2.295.2 with
// three segments: level IN "0,1,2", level IN "[1,2,3]", level IN "". Flagsmith's API and the Python SDK serve
// "segment" for every line below; @flagsmith/nodejs 9.5.0 serves "default".
//   npm install @flagsmith/nodejs@9.5.0 && node repro.mjs
import { Flagsmith, LocalFileHandler } from '@flagsmith/nodejs';

const flagsmith = new Flagsmith({
  offlineMode: true,
  offlineHandler: new LocalFileHandler(new URL('./in-operator.environment-document.json', import.meta.url).pathname),
});
for (const [feature, level] of [['banner_csv', 0], ['banner_json', 2], ['banner_json', '2'], ['banner_empty', '']]) {
  const flags = await flagsmith.getIdentityFlags('user_1', { level });
  console.log(feature, JSON.stringify(level), '->', flags.getFeatureValue(feature));
}

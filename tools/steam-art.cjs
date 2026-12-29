// Export the approved CouchKit sheets to Steam's individual PNG formats.
const sharp = require('sharp')
const path = require('node:path')
const fs = require('node:fs/promises')
const sheet = name => sharp(path.join(__dirname, 'artwork', name + '.png'))
const panels = [['Kodi', 11], ['VacuumTube', 521], ['CouchKitFetch', 1030]]

// The cream lettering is the only neutral highlight in the title area.
// Use its weakest channel as a matte to keep antialiasing on transparent logos.
async function lettering(left, top, height) {
  const width = 495
  const rgb = await sheet('covers').extract({left, top, width, height}).raw().toBuffer()
  const rgba = Buffer.alloc(width * height * 4)
  for (let i = 0, j = 0; i < rgb.length; i += 3, j += 4) {
    const light = Math.min(rgb[i], rgb[i + 1], rgb[i + 2])
    rgba.writeUInt32BE(0xfff8e900, j)
    rgba[j + 3] = Math.max(0, Math.min(255, (light - 18) * 255 / 214))
  }
  return sharp(rgba, {raw: {width, height, channels: 4}}).trim().png().toBuffer()
}

async function exportApp([name, left], row) {
  const dir = path.join(__dirname, '../assets/steam', name)
  await fs.mkdir(dir, {recursive: true})
  const save = (image, key) => image.png().toFile(path.join(dir, key + '.png'))
  const cover = await sheet('covers').extract({left, top: 45, width: 495, height: 903})
    .extend({left: 53, right: 54, extendWith: 'copy'}).png().toBuffer()
  await save(sharp(cover).resize(600, 900), 'cover')
  // Center the sofa below the app symbol and pad the background to a square.
  const sofa = await sheet('covers').extract({left, top: 544, width: 495, height: 404})
    .extend({top: 51, bottom: 40, extendWith: 'copy'}).png().toBuffer()
  await save(sharp(sofa)
    .resize(256, 256), 'icon')
  const banner = await sheet('heroes').extract({left: 0, top: row * 418 + 1, width: 1254, height: 416})
    .png().toBuffer()
  await save(sharp(banner).resize(1920, 620, {fit: 'fill'}), 'hero')

  const brand = await lettering(left, 79, 72)
  const title = await lettering(left, 165, 111)
  const label = await sharp({create: {width: 850, height: 200, channels: 4, background: '#0000'}})
    .composite([
      {input: await sharp(brand).resize(335).png().toBuffer(), left: 0, top: 0},
      {input: await sharp(title).resize(850, 125, {fit: 'inside'}).png().toBuffer(), left: 0, top: 71}
    ]).png().toBuffer()
  await save(sharp(label), 'logo')
  const compact = await sharp(label).trim().png().toBuffer()
  const text = await sharp(compact).resize(389, 145, {fit: 'inside'}).png().toBuffer()
  const {height} = await sharp(text).metadata()
  await save(sharp(banner).extract({left: 253, top: 0, width: 890, height: 416})
    .resize(920, 430).composite([{input: text, left: 45, top: Math.round((430-height)/2)}]), 'wide')
}

async function main() {
  for (const [row, panel] of panels.entries()) await exportApp(panel, row)
}
main().catch(error => {console.error(error); process.exitCode = 1})

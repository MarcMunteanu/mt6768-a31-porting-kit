/* SPDX-License-Identifier: GPL-2.0 */
/*
 * The Bluetooth firmware of the MT6768 says that it has the two "default erroneous data reporting" commands (0x0c5a, 0x0c5b)
 * and then rejects them as unknown. Android 16 aborts on that answer, so the commands are hidden from the list of supported ones.
 *
 * The HAL reads the H4 stream in pieces of any size, so the packets are followed byte by byte. No length changes.
 */
#ifndef A31_BT_QUIRK_H
#define A31_BT_QUIRK_H

#define A31_BT_ERRONEOUS_AT	25	/* octet 18 of the list, after type, event, length, credits, opcode and status */
#define A31_BT_ERRONEOUS_BITS	0x0c	/* bit 2 reads the setting, bit 3 writes it */

struct a31_bt_rx {
	unsigned char head[7];
	unsigned char header;	/* bytes of the header after the type */
	unsigned int pos;
	unsigned int size;
	int lost;		/* unknown type: leave everything alone until the next open */
};

/* Returns 1 when it hid the commands in this piece. *rejected gets the opcode of a command that the chip does not know, or 0. */
static int a31_bt_fix_rx(struct a31_bt_rx *rx, unsigned char *data, unsigned int count, unsigned int *rejected)
{
	static const unsigned char headers[] = { 0, 0, 4, 3, 2, 4 };	/* ACL, SCO, event, ISO */
	const unsigned char *h = rx->head;
	unsigned int i, at;
	int hidden = 0;

	*rejected = 0;
	for (i = 0; i < count && !rx->lost; i++) {
		at = rx->pos++;
		if (at < sizeof(rx->head))
			rx->head[at] = data[i];
		if (at == 0) {
			rx->header = data[i] < sizeof(headers) ? headers[data[i]] : 0;
			rx->size = 1 + rx->header;
			rx->lost = !rx->header;
			continue;
		}
		if (at == rx->header)
			rx->size += h[0] == 2 ? h[3] | h[4] << 8 : h[0] == 5 ? (h[3] | h[4] << 8) & 0x3fff : data[i];
		if (h[0] == 4 && at == 6) {
			if (h[1] == 0x0f && h[3] == 0x01)
				*rejected = h[5] | h[6] << 8;
			else if (h[1] == 0x0e && h[6] == 0x01)
				*rejected = h[4] | h[5] << 8;
		}
		if (at == A31_BT_ERRONEOUS_AT && h[0] == 4 && h[1] == 0x0e && h[4] == 0x02 && h[5] == 0x10 && h[6] == 0 &&
		    data[i] & A31_BT_ERRONEOUS_BITS) {
			data[i] &= ~A31_BT_ERRONEOUS_BITS;
			hidden = 1;
		}
		if (rx->pos == rx->size)
			rx->pos = 0;
	}
	return hidden;
}

#endif

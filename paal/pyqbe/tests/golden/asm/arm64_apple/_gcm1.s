.text
.balign 4
.globl _ifmv
_ifmv:
	hint	#34
	cbnz	w0, L2
	sub	w0, w1, w2
	b	L3
L2:
	add	w0, w1, w2
L3:
	ret
/* end function ifmv */

.text
.balign 4
.globl _hoist1
_hoist1:
	hint	#34
	movz	w3, #0
L5:
	sub	w0, w0, #1
	add	w3, w3, #1
	cbnz	w0, L5
	add	w0, w1, w2
	add	w0, w0, w3
	ret
/* end function hoist1 */

.text
.balign 4
.globl _hoist2
_hoist2:
	hint	#34
	add	w2, w1, w2
	movz	w1, #0
L8:
	sub	w0, w0, #1
	add	w1, w1, w2
	cbnz	w0, L8
	add	w0, w2, w1
	ret
/* end function hoist2 */


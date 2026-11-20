.text
.balign 4
.globl _t0
_t0:
	hint	#34
	mov	w0, #128
	mov	w2, #256
L1:
	mov	w1, w2
	mov	w2, w0
	lsr	w0, w1, #1
	cbnz	w0, L1
	mov	w0, w1
	ret
/* end function t0 */

.text
.balign 4
.globl _t1
_t1:
	hint	#34
	mov	w2, #256
	mov	w0, #128
L5:
	mov	w1, w2
	mov	w2, w0
	lsr	w0, w1, #1
	cbnz	w0, L5
	mov	w0, w1
	ret
/* end function t1 */


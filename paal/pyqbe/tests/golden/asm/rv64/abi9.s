.text
.balign 16
.globl f
f:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -32
	li t0, 77
	sd t0, -16(fp)
	add t0, fp, -16
	add t0, t0, 0
	ld t0, 0(t0)
	add t1, a0, 0
	sd t0, 0(t1)
	add t0, fp, -16
	add t0, t0, 8
	ld t0, 0(t0)
	add t1, a0, 8
	sd t0, 0(t1)
	add t0, fp, -16
	add t0, t0, 16
	ld t0, 0(t0)
	add t1, a0, 16
	sd t0, 0(t1)
	add t0, fp, -16
	add t0, t0, 24
	ld t0, 0(t0)
	add t1, a0, 24
	sd t0, 0(t1)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
